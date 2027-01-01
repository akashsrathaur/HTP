"""Private preview service. The caller must own the registration flow, never a client-supplied user ID."""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import timedelta
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import func, insert, select, update
from sqlalchemy.orm import Session, sessionmaker
from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import parse_authentication_credential_json
from webauthn.helpers.exceptions import WebAuthnException
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)
from webauthn.registration.verify_registration_response import VerifiedRegistration

from backend.app.registration import preview_only
from backend.app.schema import (
    authenticators,
    ceremonies,
    contacts,
    devices,
    metadata,
    passkeys,
    session_handles,
    users,
)
from backend.app.schema import sessions_table as sessions

RP = "localhost"
ORIGIN = "http://localhost:8123"
UV = UserVerificationRequirement.REQUIRED


class Denied(PermissionError):
    """No raw credential or account details."""


@dataclass(frozen=True, repr=False)
class Ceremony:
    id: UUID
    options: str


def allowed(tx: Session, user: UUID, enroll: bool) -> None:
    state = tx.scalar(select(users.c.status).where(users.c.id == user).with_for_update())
    if state != ("pending" if enroll else "active"):
        raise Denied
    if (
        enroll
        and tx.scalar(
            select(func.count())
            .select_from(contacts)
            .where(
                contacts.c.user_id == user,
                contacts.c.verified_at > func.clock_timestamp() - timedelta(minutes=10),
            )
        )
        != 2
    ):
        raise Denied


def usable(user: UUID):
    return (
        select(passkeys.c.credential, passkeys.c.public_key, passkeys.c.counter, devices.c.id)
        .select_from(passkeys)
        .join(authenticators)
        .join(devices)
        .where(
            authenticators.c.user_id == user,
            authenticators.c.revoked_at.is_(None),
            authenticators.c.expires_at > func.clock_timestamp(),
            devices.c.revoked_at.is_(None),
            devices.c.trusted,
            devices.c.risk_ticket.is_(None),
        )
    )


class Passkeys:
    def __init__(self, pool: sessionmaker[Session]) -> None:
        preview_only()
        self.pool = pool

    def begin(self, user: UUID, purpose: Literal["enroll", "login", "step_up"]) -> Ceremony:
        preview_only()
        with self.pool.begin() as tx:
            allowed(tx, user, purpose == "enroll")
            if (
                tx.execute(
                    select(func.count())
                    .select_from(ceremonies)
                    .where(
                        ceremonies.c.user_id == user,
                        ceremonies.c.created_at > func.clock_timestamp() - timedelta(minutes=1),
                    )
                ).scalar_one()
                >= 10
            ):
                raise Denied
            challenge = secrets.token_bytes(32)
            if purpose == "enroll":
                options = options_to_json(
                    generate_registration_options(
                        rp_id=RP,
                        rp_name="HTP Preview",
                        user_id=user.bytes,
                        user_name=f"demo-{user.hex}",
                        challenge=challenge,
                        authenticator_selection=AuthenticatorSelectionCriteria(
                            resident_key=ResidentKeyRequirement.REQUIRED, user_verification=UV
                        ),
                    )
                )
            elif purpose in ("login", "step_up"):
                credentials = [PublicKeyCredentialDescriptor(id=value) for value in tx.scalars(usable(user))]
                if not credentials:
                    raise Denied
                options = options_to_json(
                    generate_authentication_options(
                        rp_id=RP, challenge=challenge, allow_credentials=credentials, user_verification=UV
                    )
                )
            else:
                raise Denied
            cid = uuid4()
            tx.execute(
                insert(ceremonies).values(
                    id=cid,
                    user_id=user,
                    purpose=purpose,
                    challenge=challenge,
                    expires_at=func.clock_timestamp() + timedelta(minutes=1),
                )
            )
            return Ceremony(cid, options)

    def _consume(self, user: UUID, cid: UUID, purpose: str) -> bytes:
        preview_only()
        # Commit consumption before validation, including failed verification.
        with self.pool.begin() as tx:
            challenge = tx.scalar(
                update(ceremonies)
                .where(
                    ceremonies.c.id == cid,
                    ceremonies.c.user_id == user,
                    ceremonies.c.purpose == purpose,
                    ceremonies.c.expires_at > func.clock_timestamp(),
                    ceremonies.c.consumed_at.is_(None),
                )
                .values(consumed_at=func.clock_timestamp())
                .returning(ceremonies.c.challenge)
            )
            if challenge is None:
                raise Denied
            return challenge

    def enroll(self, user: UUID, cid: UUID, proof: str) -> UUID:
        challenge = self._consume(user, cid, "enroll")
        if len(proof) > 32768:
            raise Denied
        try:
            result = verify_registration_response(
                credential=proof,
                expected_challenge=challenge,
                expected_origin=ORIGIN,
                expected_rp_id=RP,
                require_user_verification=True,
            )
        except (WebAuthnException, ValueError, TypeError, KeyError):
            raise Denied from None
        with self.pool.begin() as tx:
            allowed(tx, user, True)
            return self.add_device(tx, user, result)

    def login(self, user: UUID, cid: UUID, proof: str) -> str:
        challenge = self._consume(user, cid, "login")
        if len(proof) > 32768:
            raise Denied
        with self.pool.begin() as tx:
            allowed(tx, user, False)
            device = self.verify_assertion(tx, user, challenge, proof)
            return self.new_session(tx, user, device)

    @staticmethod
    def _resolve(tx: Session, handle: str) -> UUID:
        if len(handle) != 43 or not handle.isascii():
            raise Denied
        return Passkeys.resolve_digest(tx, hashlib.sha256(handle.encode()).digest())

    @staticmethod
    def resolve_digest(tx: Session, fingerprint: bytes) -> UUID:
        query = (
            select(sessions.c.user_id)
            .select_from(sessions)
            .join(session_handles)
            .join(devices)
            .join(users, users.c.id == sessions.c.user_id)
            .where(
                session_handles.c.digest == fingerprint,
                users.c.status == "active",
                sessions.c.revoked_at.is_(None),
                sessions.c.expires_at > func.clock_timestamp(),
                devices.c.revoked_at.is_(None),
                devices.c.trusted,
                devices.c.risk_ticket.is_(None),
            )
        )
        user = tx.scalar(query)
        if user is None:
            raise Denied
        return user

    def resolve(self, handle: str) -> UUID:
        preview_only()
        with self.pool.begin() as tx:
            return self._resolve(tx, handle)

    def logout(self, handle: str, *, everywhere: bool = False) -> None:
        preview_only()
        with self.pool.begin() as tx:
            user = self._resolve(tx, handle)
            # Serialize against new logins, then recheck the handle under the same transaction.
            allowed(tx, user, False)
            if self._resolve(tx, handle) != user:
                raise Denied
            scope = sessions.c.user_id == user
            if not everywhere:
                sid = (
                    select(session_handles.c.session_id)
                    .where(session_handles.c.digest == hashlib.sha256(handle.encode()).digest())
                    .scalar_subquery()
                )
                scope = scope & (sessions.c.id == sid)
            tx.execute(
                update(sessions)
                .where(scope, sessions.c.revoked_at.is_(None))
                .values(revoked_at=func.clock_timestamp())
            )

    def revoke_device(self, handle: str, device: UUID) -> None:
        preview_only()
        with self.pool.begin() as tx:
            user = self._resolve(tx, handle)
            allowed(tx, user, False)
            if self._resolve(tx, handle) != user:
                raise Denied
            now = func.clock_timestamp()
            revoked = tx.scalar(
                update(devices)
                .where(devices.c.id == device, devices.c.user_id == user, devices.c.revoked_at.is_(None))
                .values(trusted=False, risk_ticket=None, revoked_at=now)
                .returning(devices.c.id)
            )
            if revoked is None:
                raise Denied
            for table in (authenticators, sessions):
                tx.execute(
                    update(table)
                    .where(table.c.device_id == device, table.c.user_id == user, table.c.revoked_at.is_(None))
                    .values(revoked_at=now)
                )

    def suspend(self, user: UUID) -> None:
        """Internal policy action. Never take an account ID from an untrusted caller."""
        preview_only()
        with self.pool.begin() as tx:
            allowed(tx, user, False)
            tx.execute(update(users).where(users.c.id == user).values(status="suspended"))
            tx.execute(
                update(sessions)
                .where(sessions.c.user_id == user, sessions.c.revoked_at.is_(None))
                .values(revoked_at=func.clock_timestamp())
            )
            tx.execute(
                update(ceremonies)
                .where(ceremonies.c.user_id == user, ceremonies.c.consumed_at.is_(None))
                .values(consumed_at=func.clock_timestamp())
            )

    @staticmethod
    def add_device(tx: Session, user: UUID, result: VerifiedRegistration) -> UUID:
        device = uuid4()
        auth = uuid4()
        tx.execute(insert(devices).values(id=device, user_id=user, trusted=True))
        tx.execute(
            insert(authenticators).values(
                id=auth, user_id=user, device_id=device, expires_at=func.now() + timedelta(days=365)
            )
        )
        tx.execute(
            insert(passkeys).values(
                authenticator_id=auth,
                credential=result.credential_id,
                public_key=result.credential_public_key,
                counter=result.sign_count,
            )
        )
        tx.execute(update(users).where(users.c.id == user).values(status="active"))
        tx.execute(
            insert(metadata.tables["notifications"]).values(
                user_id=user, template_code="device_added", expires_at=func.now() + timedelta(days=7)
            )
        )
        return device

    @staticmethod
    def verify_assertion(
        tx: Session, user: UUID, challenge: bytes, proof: str, *, origin: str = ORIGIN, rp: str = RP
    ) -> UUID:
        try:
            parsed = parse_authentication_credential_json(proof)
            if parsed.response.user_handle != user.bytes:
                raise Denied
            key = tx.execute(
                usable(user).where(passkeys.c.credential == parsed.raw_id).with_for_update()
            ).first()
            if key is None:
                raise Denied
            result = verify_authentication_response(
                credential=parsed,
                expected_challenge=challenge,
                expected_origin=origin,
                expected_rp_id=rp,
                credential_public_key=key.public_key,
                credential_current_sign_count=key.counter,
                require_user_verification=True,
            )
        except (WebAuthnException, ValueError, TypeError, KeyError):
            raise Denied from None
        tx.execute(
            update(passkeys)
            .where(passkeys.c.credential == key.credential)
            .values(counter=result.new_sign_count)
        )
        return key.id

    @staticmethod
    def new_session(tx: Session, user: UUID, device: UUID, *, local_rehearsal: bool = False) -> str:
        sid = uuid4()
        handle = secrets.token_urlsafe(32)
        tx.execute(
            insert(sessions).values(
                id=sid,
                user_id=user,
                device_id=device,
                expires_at=func.now() + timedelta(minutes=480 if local_rehearsal else 15),
            )
        )
        tx.execute(
            insert(session_handles).values(session_id=sid, digest=hashlib.sha256(handle.encode()).digest())
        )
        return handle

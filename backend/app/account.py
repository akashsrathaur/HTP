"""Single-process, loopback-only synthetic authentication. No production fallback."""

import hashlib
import json
import secrets
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta
from threading import Lock
from time import monotonic
from uuid import UUID, uuid4

from fastapi import HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.exc import IntegrityError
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
)

from backend.app import admin, developers, organization, push, wallet
from backend.app.passkeys import ORIGIN, RP, UV, Denied, Passkeys, allowed
from backend.app.registration import Channel, Registration, SyntheticInbox, Unavailable, preview_only
from backend.app.schema import authenticators, devices, metadata, passkeys, recovery_keys, session_handles
from backend.app.schema import sessions_table as sessions

SESSION = "__Host-htp"
FLOW = "__Host-htp-flow"
ADMIN = "__Host-htp-review"
STEP = (
    organization.ACTIONS
    | developers.ACTIONS
    | admin.ACTIONS
    | {
        "admin_open",
        "export_data",
        "delete_account",
        "approve_qr",
        "link",
        "scanner_link",
        "unlink",
        "permit",
        "retire",
        "backup",
        "add",
        "revoke",
        "logout_all",
    }
)


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    action: str = Field(pattern="^[a-z_]{2,24}$")
    proof: str = Field(default="", max_length=32768)
    key: str = Field(default="", max_length=43)
    target: str = Field(default="", max_length=36)


@dataclass(repr=False)
class Flow:
    stage: str
    user: UUID = field(default_factory=uuid4)
    email: UUID = field(default_factory=uuid4)
    mobile: UUID = field(default_factory=uuid4)
    challenge: bytes = field(default_factory=lambda: secrets.token_bytes(32))
    bound: bytes = b""
    review_key: bytes = b""
    target: str = ""
    handle: UUID = field(default_factory=uuid4)
    destination: push.Destination | None = None
    recovery: UUID | None = None
    deadline: float = field(default_factory=lambda: monotonic() + 60)


def digest(value: str) -> bytes:
    return hashlib.sha256(value.encode("ascii")).digest()


def cookie(response: Response, name: str, value: str, ttl: int) -> None:
    response.set_cookie(name, value, max_age=ttl, secure=True, httponly=True, samesite="strict", path="/")


def require(condition: bool) -> None:
    if not condition:
        raise Denied


def account_session(tx: Session, token: str) -> UUID:
    user = Passkeys._resolve(tx, token)
    allowed(tx, user, False)
    require(Passkeys._resolve(tx, token) == user)
    return user


def alert(tx: Session, user: UUID, code: str) -> None:
    tx.execute(
        insert(metadata.tables["notifications"]).values(
            user_id=user, template_code=code, expires_at=func.now() + timedelta(days=7)
        )
    )


def invalidate(tx: Session, user: UUID, device: UUID | None = None) -> None:
    for table in (sessions, authenticators, devices):
        condition = table.c.user_id == user
        if device is not None:
            condition = condition & ((table.c.id if table is devices else table.c.device_id) == device)
        tx.execute(
            update(table)
            .where(condition, table.c.revoked_at.is_(None))
            .values(
                revoked_at=func.clock_timestamp(),
                **({"trusted": False, "risk_ticket": None} if table is devices else {}),
            )
        )
    alert(tx, user, "device_removed" if device else "access_replaced")


class Account:
    """Short continuations are single use. Losing this process cancels all pending operations."""

    def __init__(
        self, pool: sessionmaker[Session], *, sim_risk: Callable[[UUID, UUID], bool] | None = None
    ) -> None:
        # Optional server-side veto only. Never substitute SIM signals for user verification.
        self.transport = push.configured()
        self.sim_risk = sim_risk
        self.pool = pool
        self.inbox = SyntheticInbox()
        self.registration = Registration(pool, self.inbox)
        self.auth = Passkeys(pool)
        self.pending: dict[bytes, Flow] = {}
        self.links: dict[bytes, Flow] = {}
        self.reviews: dict[bytes, Flow] = {}
        self.lock = Lock()
        self.requests: deque[float] = deque()
        self.starts: deque[float] = deque()

    def limit(self, action: str) -> None:
        now = monotonic()
        self.reviews = {k: v for k, v in self.reviews.items() if v.deadline > now}
        self.links = {k: v for k, v in self.links.items() if v.deadline > now}
        self.pending = {k: v for k, v in self.pending.items() if v.deadline > now}
        for queue, cap in ((self.requests, 120), (self.starts, 12)):
            if queue is self.starts and action not in {"register", "recover"}:
                continue
            while queue and queue[0] <= now - 60:
                queue.popleft()
            if len(queue) >= cap:
                raise HTTPException(429)
            queue.append(now)

    def next(self, response: Response, flow: Flow, options: str = "") -> dict:
        value = secrets.token_urlsafe(32)
        self.pending[digest(value)] = flow
        cookie(response, FLOW, value, 60)
        data: dict = {"stage": flow.stage}
        if options:
            data["options"] = json.loads(options)
        return data

    def create(self, response: Response, flow: Flow) -> dict:
        backup = flow.stage == "save_backup"
        handle = flow.handle if backup else flow.user
        options = generate_registration_options(
            rp_id=RP,
            rp_name="HTP Preview",
            user_id=handle.bytes,
            user_name=("backup-" if backup else "demo-") + handle.hex,
            challenge=flow.challenge,
            authenticator_selection=AuthenticatorSelectionCriteria(
                resident_key=ResidentKeyRequirement.REQUIRED, user_verification=UV
            ),
        )
        return self.next(response, flow, options_to_json(options))

    def describe(self, token: str) -> dict:
        if not token:
            return {"stage": "guest"}
        with self.pool.begin() as tx:
            user = account_session(tx, token)
            current = tx.scalar(
                select(sessions.c.device_id)
                .join(session_handles)
                .where(session_handles.c.digest == digest(token))
            )
            rows = tx.execute(
                select(devices.c.id, devices.c.created_at)
                .where(devices.c.user_id == user, devices.c.revoked_at.is_(None))
                .order_by(devices.c.created_at)
            ).all()
            notices = metadata.tables["notifications"]
            return {
                "stage": "active",
                "reports": admin.status(tx, user),
                "reviewer": bool(organization.reviewer(tx, user) and not organization.membership(tx, user)),
                "wallet": wallet.dashboard(tx, user),
                "devices": [
                    {"id": str(row.id), "current": row.id == current, "created": row.created_at.isoformat()}
                    for row in rows
                ],
                "backup": tx.scalar(select(recovery_keys.c.id).where(recovery_keys.c.user_id == user))
                is not None,
                "alerts": list(
                    tx.scalars(
                        select(notices.c.template_code)
                        .where(notices.c.user_id == user, notices.c.expires_at > func.now())
                        .order_by(notices.c.created_at.desc())
                        .limit(3)
                    )
                ),
            }

    def authorize(self, tx, user, token, review):
        grant = self.reviews.get(review)
        if grant is None:
            raise Denied
        require(
            grant.user == user
            and grant.deadline > monotonic()
            and secrets.compare_digest(grant.bound, digest(token))
        )
        return admin.duty(tx, user)

    def command(self, cmd: Command, request: Request, response: Response) -> dict:
        preview_only()
        token = request.cookies.get(SESSION, "")
        action = cmd.action
        with self.lock:
            self.limit(action)
            review = digest(request.cookies.get(ADMIN, ""))
            if action in {"admin_end", "logout"}:
                ended = self.reviews.pop(review, None)
                if ended:
                    with self.pool.begin() as tx:
                        admin.log(tx, ended.user, "admin_end")
                cookie(response, ADMIN, "", 0)
                if action == "admin_end":
                    return {"stage": "active"}
            if action == "admin_view":
                grant = self.reviews.get(review)
                if grant is None:
                    raise Denied
                with self.pool.begin() as tx:
                    require(account_session(tx, token) == grant.user)
                    require(secrets.compare_digest(grant.bound, digest(token)))
                    summary = admin.overview(tx, grant.user)
                    require(grant.deadline > monotonic())
                    return summary
            if action == "organization":
                with self.pool.begin() as tx:
                    who = account_session(tx, token)
                    if organization.reviewer(tx, who):
                        require(self.authorize(tx, who, token, review) == "reviewer")
                        admin.log(tx, who, "org_view")
                    return organization.describe(tx, who)
            if action in {"report_fraud", "report_credential", "report_support"}:
                with self.pool.begin() as tx:
                    admin.report(
                        tx, account_session(tx, token), action[7:], UUID(cmd.target) if cmd.target else None
                    )
                return {"stage": "active"}
            if action == "status":
                try:
                    return self.describe(token)
                except Denied:
                    cookie(response, SESSION, "", 0)
                    return {"stage": "guest"}
            flow = self.pending.pop(digest(request.cookies.get(FLOW, "")), None)
            cookie(response, FLOW, "", 0)
            if action == "cancel":
                return self.describe(token)
            if action == "logout":
                if token:
                    self.auth.logout(token)
                cookie(response, SESSION, "", 0)
                return {"stage": "guest"}
            if action == "register":
                require(not token)
                start = Flow("email")
                start.user = self.registration.start(start.email, start.mobile)
                return self.next(response, start)
            if action == "login":
                require(not token)
                login = Flow("signin")
                return self.next(
                    response,
                    login,
                    options_to_json(
                        generate_authentication_options(
                            rp_id=RP, challenge=login.challenge, user_verification=UV
                        )
                    ),
                )
            if action == "recover":
                require(not token and len(cmd.key) == 43)
                with self.pool.begin() as tx:
                    row = tx.execute(
                        select(recovery_keys).where(recovery_keys.c.digest == digest(cmd.key))
                    ).first()
                    if row is None:
                        raise Denied
                    allowed(tx, row.user_id, False)
                    restore = Flow("confirm_backup", row.user_id, recovery=row.id)
                    return self.next(
                        response,
                        restore,
                        options_to_json(
                            generate_authentication_options(
                                rp_id=RP,
                                challenge=restore.challenge,
                                allow_credentials=[PublicKeyCredentialDescriptor(id=row.credential)],
                                user_verification=UV,
                            )
                        ),
                    )
            if action in {"issue", "submit", "check"}:
                with self.pool.begin() as tx:
                    uid = account_session(tx, token)
                    if action == "issue":
                        wallet.enroll(tx, uid, cmd.target)
                    else:
                        wallet.operate(tx, uid, UUID(cmd.target), action)
                return {"stage": "active"}
            if action in STEP:
                uid = self.auth.resolve(token)
                if action in admin.ACTIONS:
                    with self.pool.begin() as tx:
                        self.authorize(tx, uid, token, review)
                ceremony = self.auth.begin(uid, "step_up")
                return self.next(
                    response,
                    Flow(
                        "confirm",
                        uid,
                        handle=ceremony.id,
                        review_key=review if action in admin.ACTIONS else b"",
                        bound=digest(token),
                        target=action + ":" + cmd.target,
                    ),
                    ceremony.options,
                )
            if flow is None or action != flow.stage or flow.deadline <= monotonic():
                raise Denied
            if flow.bound:
                require(secrets.compare_digest(flow.bound, digest(token)))
            else:
                require(not token)
            if action in ("email", "mobile"):
                alias = flow.email if action == "email" else flow.mobile
                channel: Channel = "email" if action == "email" else "mobile"
                cid = self.registration.issue(flow.user, channel)
                require(self.registration.verify(flow.user, channel, cid, self.inbox.take(channel, alias)))
                if channel == "email":
                    return self.next(response, Flow("mobile", flow.user, mobile=flow.mobile))
                return self.create(response, Flow("enroll", flow.user))
            if action == "signin":
                handle = parse_authentication_credential_json(cmd.proof).response.user_handle
                if not handle or len(handle) != 16:
                    raise Denied
                uid = UUID(bytes=handle)
                with self.pool.begin() as tx:
                    allowed(tx, uid, False)
                    device = self.auth.verify_assertion(tx, uid, flow.challenge, cmd.proof)
                    if self.sim_risk is not None:
                        require(self.sim_risk(uid, device) is False)
                    value = self.auth.new_session(tx, uid, device)
                cookie(response, SESSION, value, 900)
                return {"stage": "active"}
            if action == "confirm":
                return self.step(flow, cmd.proof, token, response, review)
            if action == "confirm_backup":
                with self.pool.begin() as tx:
                    allowed(tx, flow.user, False)
                    key = tx.execute(
                        select(recovery_keys)
                        .where(recovery_keys.c.id == flow.recovery, recovery_keys.c.user_id == flow.user)
                        .with_for_update()
                    ).first()
                    if key is None:
                        raise Denied
                    parsed = parse_authentication_credential_json(cmd.proof)
                    require(
                        parsed.raw_id == key.credential and parsed.response.user_handle == key.handle.bytes
                    )
                    result = verify_authentication_response(
                        credential=parsed,
                        expected_challenge=flow.challenge,
                        expected_rp_id=RP,
                        expected_origin=ORIGIN,
                        credential_public_key=key.public_key,
                        credential_current_sign_count=key.counter,
                        require_user_verification=True,
                    )
                    tx.execute(
                        update(recovery_keys)
                        .where(recovery_keys.c.id == key.id)
                        .values(counter=result.new_sign_count)
                    )
                return self.create(response, Flow("replace", flow.user, recovery=flow.recovery))
            return self.finish(flow, cmd.proof, token)

    def notify_scan(self, key: str) -> None:
        if self.transport is None:
            return
        from backend.app.schema import qr

        destinations: set[push.Destination] = set()
        with self.lock, self.pool.begin() as tx:
            owner = tx.scalar(
                select(qr.c.user_id).where(
                    qr.c.id == UUID(key), qr.c.state == "pending", qr.c.expires_at > func.clock_timestamp()
                )
            )
            if not owner:
                return
            for link in self.links.values():
                if link.user != owner or not link.destination or link.deadline <= monotonic():
                    continue
                try:
                    if Passkeys.resolve_digest(tx, link.bound) != owner:
                        continue
                except Denied:
                    continue
                destinations.add(link.destination)
        for destination in destinations:
            push.alert(self.transport, destination)

    def mobile(self, cmd: Command) -> dict:
        preview_only()
        with self.lock, self.pool.begin() as tx:
            self.limit("mobile")
            pairing = cmd.action == "pair"
            key = digest(cmd.key)
            link = self.links.get(key)
            if link is None or link.stage != ("link" if pairing else "mobile"):
                raise Denied
            allowed(tx, link.user, False)
            require(Passkeys.resolve_digest(tx, link.bound) == link.user)
            from backend.app.qr_preview import QRCommand, execute

            staff = link.target == "staff"
            result: dict = {}
            if pairing:
                self.links.pop(key)
                token = secrets.token_urlsafe(32)
                self.links[digest(token)] = Flow(
                    "mobile", link.user, bound=link.bound, target=link.target, deadline=monotonic() + 600
                )
                result["token"] = token
                if staff:
                    access = execute(tx, link.user, QRCommand(action="access"))
                    require(access.get("scanner") is True)
                    return {**result, **access}
            elif cmd.action == "disconnect":
                self.links.pop(key)
                return {}
            elif staff:
                if cmd.action == "scan":
                    return execute(
                        tx, link.user, QRCommand(action="scan", reference=cmd.proof, claim=cmd.target)
                    )
                require(cmd.action in ("watch", "consume"))
                return execute(
                    tx,
                    link.user,
                    QRCommand(
                        action=cmd.action,
                        target=UUID(cmd.target),
                        retry=UUID(cmd.proof) if cmd.action == "consume" else None,
                    ),
                )
            elif cmd.action == "push_off":
                link.destination = None
                return {}
            elif cmd.action == "push_on":
                require(self.transport is not None and self.transport.supports(cmd.target))
                destination = push.Destination(cmd.target, cmd.proof)
                for other in self.links.values():
                    if other.destination == destination:
                        other.destination = None
                link.destination = destination
                return {}
            elif cmd.action == "security":
                return {
                    "push": self.transport is not None and self.transport.supports(cmd.target),
                    "devices": [
                        d.isoformat()
                        for d in tx.scalars(
                            select(devices.c.created_at)
                            .where(devices.c.user_id == link.user, devices.c.revoked_at.is_(None))
                            .order_by(devices.c.created_at)
                        )
                    ],
                    "backup": tx.scalar(
                        select(recovery_keys.c.id).where(recovery_keys.c.user_id == link.user)
                    )
                    is not None,
                }
            elif cmd.action in {"history", "withdraw"}:
                from backend.app import consent

                if cmd.action == "withdraw":
                    consent.withdraw(tx, link.user, UUID(cmd.target))
                return {"history": consent.history(tx, link.user)}
            elif cmd.action in {"qr_issue", "qr_status", "qr_cancel", "qr_reject", "qr_revoke", "qr_refresh"}:
                return execute(tx, link.user, QRCommand(action=cmd.action[3:], target=UUID(cmd.target)))
            elif cmd.action == "issue":
                wallet.enroll(tx, link.user, cmd.target)
            elif cmd.action in {"submit", "check", "retire"}:
                if cmd.action == "retire":
                    permit = self.links.get(digest(cmd.proof))
                    if (
                        permit is None
                        or permit.stage != "permit"
                        or permit.bound != link.bound
                        or permit.target != cmd.target
                    ):
                        raise Denied
                    self.links.pop(digest(cmd.proof))
                wallet.operate(tx, link.user, UUID(cmd.target), cmd.action)
            else:
                require(cmd.action == "status")
            result["wallet"] = wallet.dashboard(tx, link.user)
            return result

    def step(self, flow: Flow, proof: str, token: str, response: Response, review: bytes = b"") -> dict:
        challenge = self.auth._consume(flow.user, flow.handle, "step_up")
        action, _, target = flow.target.partition(":")
        with self.pool.begin() as tx:
            require(account_session(tx, token) == flow.user)
            self.auth.verify_assertion(tx, flow.user, challenge, proof)
            if action == "admin_open":
                require(not target)
                result = admin.overview(tx, flow.user)
                admin.log(tx, flow.user, "admin_open")
                value = secrets.token_urlsafe(32)
                self.reviews = {k: v for k, v in self.reviews.items() if v.bound != digest(token)}
                self.reviews[digest(value)] = Flow(
                    "review", flow.user, bound=digest(token), deadline=monotonic() + 300
                )
                cookie(response, ADMIN, value, 300)
                return result
            if action in {"export_data", "delete_account"}:
                from backend.app import privacy

                require(not target)
                if action == "export_data":
                    return {"stage": "download", "archive": privacy.export(tx, flow.user)}
                privacy.erase(tx, flow.user)
                self.links = {k: v for k, v in self.links.items() if v.user != flow.user}
                self.pending = {k: v for k, v in self.pending.items() if v.user != flow.user}
                cookie(response, SESSION, "", 0)
                return {"stage": "deleted"}
            if action in admin.ACTIONS:
                require(secrets.compare_digest(flow.review_key, review))
                self.authorize(tx, flow.user, token, review)
                admin.change(tx, flow.user, action, target)
                return admin.overview(tx, flow.user)
            if action in developers.ACTIONS:
                require(not target)
                return developers.manage(tx, flow.user, action)
            if action in organization.ACTIONS:
                organization.mutate(tx, flow.user, action, target)
                return {"stage": "active"}
            if action == "approve_qr":
                from backend.app import disposable

                request_id = UUID(target)
                key = tx.scalar(
                    select(disposable.qr.c.id).where(
                        disposable.qr.c.user_id == flow.user, disposable.qr.c.request_id == request_id
                    )
                )
                require(key is not None)
                disposable.decide(tx, flow.user, key, request_id, True)
                return {"stage": "active"}
            if action == "unlink":
                self.links = {k: v for k, v in self.links.items() if v.user != flow.user}
                return {"stage": "active"}
            if action in {"link", "permit", "scanner_link"}:
                if action == "scanner_link":
                    from backend.app.qr_preview import membership

                    membership(tx, flow.user)
                if action == "permit":
                    require(
                        any(
                            c["id"] == target and c["status"] != "revoked"
                            for c in wallet.dashboard(tx, flow.user)
                        )
                    )
                else:
                    require(not target)
                code = f"{secrets.randbelow(10**12):012d}"
                require(digest(code) not in self.links)
                self.links = {
                    k: v
                    for k, v in self.links.items()
                    if not (
                        v.bound == flow.bound and v.stage == ("link" if action == "scanner_link" else action)
                    )
                }
                self.links[digest(code)] = Flow(
                    "link" if action == "scanner_link" else action,
                    flow.user,
                    bound=flow.bound,
                    target="staff" if action == "scanner_link" else target,
                )
                return {"stage": "code", "kit": code}
            if action == "logout_all":
                tx.execute(
                    update(sessions)
                    .where(sessions.c.user_id == flow.user, sessions.c.revoked_at.is_(None))
                    .values(revoked_at=func.now())
                )
                cookie(response, SESSION, "", 0)
                return {"stage": "guest"}
            if action == "retire":
                wallet.operate(tx, flow.user, UUID(target), action)
                return {"stage": "active"}
            if action == "revoke":
                device = UUID(target)
                active = set(
                    tx.scalars(
                        select(devices.c.id).where(
                            devices.c.user_id == flow.user, devices.c.revoked_at.is_(None)
                        )
                    )
                )
                require(device in active and len(active) > 1)
                invalidate(tx, flow.user, device)
                return {"stage": "active"}
            require(action in ("add", "backup"))
            return self.create(
                response,
                Flow("save_backup" if action == "backup" else "save_device", flow.user, bound=flow.bound),
            )

    def finish(self, flow: Flow, proof: str, token: str) -> dict:
        require(flow.stage in {"enroll", "replace", "save_device", "save_backup"})
        result = verify_registration_response(
            credential=proof,
            expected_challenge=flow.challenge,
            expected_origin=ORIGIN,
            expected_rp_id=RP,
            require_user_verification=True,
        )
        with self.pool.begin() as tx:
            allowed(tx, flow.user, flow.stage == "enroll")
            if flow.bound:
                require(account_session(tx, token) == flow.user)
            require(
                tx.scalar(select(passkeys.c.id).where(passkeys.c.credential == result.credential_id)) is None
            )
            require(
                tx.scalar(
                    select(recovery_keys.c.id).where(recovery_keys.c.credential == result.credential_id)
                )
                is None
            )
            if flow.stage == "save_backup":
                secret = secrets.token_urlsafe(32)
                tx.execute(delete(recovery_keys).where(recovery_keys.c.user_id == flow.user))
                tx.execute(
                    insert(recovery_keys).values(
                        user_id=flow.user,
                        handle=flow.handle,
                        digest=digest(secret),
                        credential=result.credential_id,
                        public_key=result.credential_public_key,
                        counter=result.sign_count,
                    )
                )
                alert(tx, flow.user, "recovery_configured")
                return {"stage": "saved", "kit": secret}
            if flow.stage == "replace":
                deleted = tx.scalar(
                    delete(recovery_keys)
                    .where(recovery_keys.c.id == flow.recovery, recovery_keys.c.user_id == flow.user)
                    .returning(recovery_keys.c.id)
                )
                require(deleted is not None)
                invalidate(tx, flow.user)
            self.auth.add_device(tx, flow.user, result)
        return {"stage": "active" if token else "registered"}


def dispatch(cmd: Command, request: Request, response: Response) -> dict:
    try:
        return request.app.state.account.command(cmd, request, response)
    except (ValueError, TypeError, KeyError, WebAuthnException, PermissionError, Unavailable, IntegrityError):
        with request.app.state.account.pool.begin() as tx:
            try:
                actor = account_session(tx, request.cookies.get(SESSION, ""))
            except (PermissionError, ValueError):
                actor = None
            admin.log(tx, actor, "denied")
        raise HTTPException(403) from None


def mobile_dispatch(cmd: Command, request: Request) -> dict:
    try:
        result = request.app.state.account.mobile(cmd)
        if cmd.action == "scan":
            request.app.state.account.notify_scan(result["id"])
        return result
    except (ValueError, PermissionError, IntegrityError):
        raise HTTPException(403) from None

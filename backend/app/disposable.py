"""Internal synthetic transaction boundary. No payloads, URLs or personal data in output logs."""

import hashlib
import json
import os
import re
import secrets
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

from sqlalchemy import func, insert, select, update
from sqlalchemy.orm import Session

from backend.app import claims
from backend.app.passkeys import Denied, allowed
from backend.app.schema import consents, grants, members, metadata, qr, requests
from backend.app.verifier import SCAN, authorize
from backend.app.wallet import operate


def lifetime():
    seconds = int(os.getenv("HTP_QR_SECONDS", "60"))
    if not 15 <= seconds <= 120:
        raise Denied
    return timedelta(seconds=seconds)


receipts = metadata.tables["verification_receipts"]


@dataclass(frozen=True, repr=False)
class Ticket:
    id: UUID
    reference: str


def issue(tx: Session, owner: UUID, card: UUID) -> Ticket:
    operate(tx, owner, card, "claim")
    ref = secrets.token_urlsafe(32)
    key = tx.execute(
        insert(qr)
        .values(
            user_id=owner,
            credential_id=card,
            state="generated",
            digest=hashlib.sha256(ref.encode()).digest(),
            expires_at=func.clock_timestamp() + lifetime(),
        )
        .returning(qr.c.id)
    ).scalar_one()
    return Ticket(key, ref)


def verifier(tx, org, actor):
    authorize(tx, org, actor, SCAN)


def binding(row) -> bytes:
    values = [
        str(row.id),
        str(row.user_id),
        str(row.credential_id),
        str(row.organization_id),
        str(row.member_id),
        row.purpose,
        row.claim,
        row.expires_at.timestamp(),
        row.profile_code,
        row.evidence_digest.hex() if row.evidence_digest else None,
    ]
    return hashlib.sha256(json.dumps(values).encode()).digest()


def transition(tx, row, state, org=None, **values):
    changed = tx.scalar(
        update(qr)
        .where(qr.c.id == row.id, qr.c.state == row.state, qr.c.expires_at > func.clock_timestamp())
        .values(state=state, **values)
        .returning(qr.c.id)
    )
    if not changed:
        raise Denied
    if org:
        tx.execute(
            insert(metadata.tables["audit_events"]).values(
                organization_id=org,
                event_code="qr_" + state,
                expires_at=func.clock_timestamp() + timedelta(days=7),
            )
        )


def scan(tx: Session, org: UUID, actor: UUID, reference: str, claim: str = claims.DEFAULT) -> UUID:
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", reference):
        raise Denied
    return scan_digest(tx, org, actor, hashlib.sha256(reference.encode()).digest(), claim)


def scan_digest(tx: Session, org: UUID, actor: UUID, fingerprint: bytes, claim: str = claims.DEFAULT) -> UUID:
    """Internal lookup shared by full references and short-lived server-side aliases."""
    verifier(tx, org, actor)
    owner = tx.scalar(select(qr.c.user_id).where(qr.c.digest == fingerprint))
    if not owner:
        raise Denied
    allowed(tx, owner, False)
    row = tx.execute(
        select(qr).where(qr.c.digest == fingerprint, qr.c.user_id == owner).with_for_update()
    ).first()
    if not row or row.state != "generated" or row.expires_at <= tx.scalar(select(func.clock_timestamp())):
        raise Denied
    if tx.scalar(select(members.c.user_id).where(members.c.id == actor)) == row.user_id:
        raise Denied
    operate(tx, row.user_id, row.credential_id, "claim")
    code = claims.profile(tx, org)
    claims.describe(code, claim)
    _, stamp = claims.evidence(tx, owner, row.credential_id, claim)
    request = tx.execute(
        insert(requests)
        .values(
            organization_id=org,
            member_id=actor,
            user_id=row.user_id,
            credential_id=row.credential_id,
            purpose=claims.PURPOSES[claim],
            claim=claim,
            profile_code=code,
            evidence_digest=stamp,
            expires_at=row.expires_at,
        )
        .returning(requests)
    ).one()
    transition(tx, row, "pending", org, request_id=request.id, binding=binding(request))
    return request.id


def bound(tx, row):
    request = tx.execute(select(requests).where(requests.c.id == row.request_id).with_for_update()).first()
    if not request or binding(request) != row.binding:
        raise Denied
    verifier(tx, request.organization_id, request.member_id)
    return request


def decide(tx: Session, owner: UUID, key: UUID, request_id: UUID, approve: bool) -> None:
    row = tx.execute(select(qr).where(qr.c.id == key, qr.c.user_id == owner).with_for_update()).first()
    if not row or row.state != "pending" or row.request_id != request_id or type(approve) is not bool:
        raise Denied
    request = bound(tx, row)
    if approve:
        claims.validate(tx, request)
        operate(tx, owner, row.credential_id, "claim")
    transition(tx, row, "approved" if approve else "rejected", request.organization_id)
    tx.execute(
        insert(consents).values(
            organization_id=request.organization_id, request_id=request_id, approved=approve
        )
    )


def cancel(tx: Session, owner: UUID, key: UUID, *, revoke: bool = False) -> None:
    row = tx.execute(select(qr).where(qr.c.id == key, qr.c.user_id == owner).with_for_update()).first()
    if not row or row.state not in ("generated", "pending", "approved"):
        raise Denied
    org = (
        tx.scalar(select(requests.c.organization_id).where(requests.c.id == row.request_id))
        if row.request_id
        else None
    )
    transition(tx, row, "revoked" if revoke else "cancelled", org)


def consume(tx: Session, org: UUID, actor: UUID, request_id: UUID, retry: UUID) -> UUID:
    """Return only a verifier receipt. A retry cannot create another grant."""
    # Owner actions already hold the user lock. Take it before the QR lock here too.
    owner = tx.scalar(select(qr.c.user_id).where(qr.c.request_id == request_id))
    if not owner:
        raise Denied
    allowed(tx, owner, False)
    row = tx.execute(
        select(qr).where(qr.c.request_id == request_id, qr.c.user_id == owner).with_for_update()
    ).first()
    if not row or row.state not in ("approved", "consumed"):
        raise Denied
    request = bound(tx, row)
    if (request.organization_id, request.member_id) != (org, actor):
        raise Denied
    if row.state == "consumed":
        if row.retry_id != retry:
            raise Denied
        return tx.execute(
            select(receipts.c.id).where(
                receipts.c.request_id == request_id, receipts.c.audience == "verifier"
            )
        ).scalar_one()
    operate(tx, row.user_id, row.credential_id, "claim")
    transition(tx, row, "consumed", org, retry_id=retry)
    tx.execute(insert(grants).values(organization_id=org, request_id=request_id, approved=True))
    claims.release(tx, request)
    for audience in ("wallet", "verifier"):
        result = tx.execute(
            insert(receipts)
            .values(organization_id=org, request_id=request_id, audience=audience)
            .returning(receipts.c.id)
        ).scalar_one()
    return result


def status(tx: Session, owner: UUID, key: UUID) -> str:
    row = tx.execute(select(qr).where(qr.c.user_id == owner, qr.c.id == key)).first()
    if not row:
        raise Denied
    if row.state in ("generated", "pending", "approved") and row.expires_at <= tx.scalar(
        select(func.clock_timestamp())
    ):
        return "expired"
    return row.state


def refresh(tx: Session, owner: UUID, key: UUID) -> Ticket:
    row = tx.execute(select(qr).where(qr.c.id == key, qr.c.user_id == owner).with_for_update()).first()
    if not row or row.state != "generated":
        raise Denied
    if status(tx, owner, key) != "expired":
        cancel(tx, owner, key)
    return issue(tx, owner, row.credential_id)

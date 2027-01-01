"""Owner history and the only supported synthetic disclosure policy."""

import json
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app import claims
from backend.app.disposable import binding, cancel, receipts
from backend.app.passkeys import Denied, allowed
from backend.app.schema import consents, grants, qr, released, requests

policy = claims.policy


def history(tx: Session, owner: UUID) -> list[dict]:
    allowed(tx, owner, False)
    rows = tx.execute(
        select(
            requests,
            qr.c.id.label("transaction_id"),
            qr.c.binding,
            qr.c.state,
            consents.c.created_at.label("decided"),
            consents.c.approved,
            receipts.c.id.label("receipt"),
        )
        .select_from(qr)
        .join(requests, qr.c.request_id == requests.c.id)
        .join(consents, consents.c.request_id == requests.c.id)
        .outerjoin(receipts, (receipts.c.request_id == requests.c.id) & (receipts.c.audience == "wallet"))
        .where(
            qr.c.user_id == owner,
            requests.c.user_id == owner,
            requests.c.expires_at + claims.RECEIPT_TTL > func.clock_timestamp(),
        )
        .order_by(consents.c.created_at.desc(), requests.c.id)
        .limit(20)
    ).all()
    now = tx.scalar(select(func.clock_timestamp()))
    result = []
    for row in rows:
        if binding(row) != row.binding:
            raise Denied
        policy(row.purpose, row.claim)
        state = "expired" if row.state == "approved" and row.expires_at <= now else row.state
        result.append(
            {
                **claims.describe(row.profile_code, row.claim),
                "deleteAt": (row.expires_at + claims.RECEIPT_TTL).isoformat(),
                "withdraw": str(row.transaction_id) if state == "approved" else None,
                "organization": str(row.organization_id),
                "decided": row.decided.isoformat(),
                "approved": row.approved,
                "state": state,
                "receipt": str(row.receipt) if row.receipt else None,
            }
        )
    return result


def validity(tx: Session, request) -> dict:
    # Called only after checking the current verifier, bound request and consumed state.
    policy(request.purpose, request.claim)
    if not tx.scalar(
        select(grants.c.id).where(
            grants.c.request_id == request.id,
            grants.c.organization_id == request.organization_id,
            grants.c.approved,
        )
    ):
        raise Denied
    value = tx.scalar(
        select(released.c.value).where(
            released.c.organization_id == request.organization_id,
            released.c.request_id == request.id,
            released.c.expires_at > func.clock_timestamp(),
        )
    )
    return {} if value is None else {request.claim: json.loads(value)}


def withdraw(tx: Session, owner: UUID, key: UUID) -> None:
    allowed(tx, owner, False)
    if not tx.scalar(
        select(qr.c.id)
        .where(qr.c.id == key, qr.c.user_id == owner, qr.c.state == "approved")
        .with_for_update()
    ):
        raise Denied
    cancel(tx, owner, key, revoke=True)

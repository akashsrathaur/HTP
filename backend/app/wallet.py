"""Synthetic credentials only. Callers derive the actor from a verified session."""

from collections.abc import Callable
from datetime import timedelta
from uuid import UUID

from sqlalchemy import func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from backend.app.passkeys import Denied, allowed
from backend.app.schema import credentials as cards
from backend.app.schema import issuer_fixtures as fixtures
from backend.app.schema import providers

KINDS = ("aadhaar", "pan", "driving_licence", "passport", "voter_id")
ISSUER = "synthetic-demo-v1"


def demo_provider(tx: Session, user: UUID, kind: str, reference: UUID) -> bool:
    return (
        tx.scalar(
            select(fixtures.c.approved).where(
                fixtures.c.user_id == user, fixtures.c.kind == kind, fixtures.c.credential_id == reference
            )
        )
        is True
    )


def owned(user: UUID):
    return (
        select(cards)
        .join(providers)
        .where(
            cards.c.user_id == user,
            providers.c.code == ISSUER,
            providers.c.environment == "synthetic",
            cards.c.kind.in_(KINDS),
        )
    )


def enroll(tx: Session, user: UUID, kind: str) -> UUID:
    allowed(tx, user, False)
    if kind not in KINDS or tx.execute(owned(user).where(cards.c.kind == kind)).first():
        raise Denied
    tx.execute(pg_insert(providers).values(code=ISSUER, environment="synthetic").on_conflict_do_nothing())
    issuer = tx.scalar(select(providers.c.id).where(providers.c.code == ISSUER))
    reference = tx.execute(
        insert(cards)
        .values(
            user_id=user,
            provider_id=issuer,
            kind=kind,
            status="unverified",
            expires_at=func.clock_timestamp() + timedelta(days=30),
        )
        .returning(cards.c.id)
    ).scalar_one()
    # Seed a synthetic positive fixture independently of the unverified wallet status.
    tx.execute(
        insert(fixtures).values(
            user_id=user,
            kind=kind,
            credential_id=reference,
            approved=True,
            evidence_code="demo-adult-v1" if kind == "passport" else None,
        )
    )
    return reference


def effective(row, now) -> str:
    if row.status not in ("revoked", "suspended") and row.expires_at <= now:
        return "expired"
    return row.status


def dashboard(tx: Session, user: UUID) -> list[dict]:
    allowed(tx, user, False)
    rows = tx.execute(owned(user).order_by(cards.c.kind)).all()
    now = tx.scalar(select(func.clock_timestamp()))

    def display(row):
        state = effective(row, now)
        if state == "verified" and not demo_provider(tx, user, row.kind, row.id):
            return "suspended"
        return state

    return [
        {
            "id": str(row.id),
            "kind": row.kind,
            "status": state,
            "expires": row.expires_at.isoformat(),
            "issuer": ISSUER,
            "assurance": "synthetic" if state == "verified" else "none",
        }
        for row in rows
        for state in [display(row)]
    ]


def operate(
    tx: Session, user: UUID, card: UUID, action: str, provider: Callable[[str, UUID], object] | None = None
) -> None:
    allowed(tx, user, False)
    row = tx.execute(owned(user).where(cards.c.id == card).with_for_update(of=cards)).first()
    if row is None:
        raise Denied
    now = tx.execute(select(func.clock_timestamp())).scalar_one()
    status = effective(row, now)
    expires = row.expires_at
    if action == "claim" and status == "verified" and demo_provider(tx, user, row.kind, card):
        return
    if action == "retire" and status != "revoked":
        from backend.app.schema import cases

        tx.execute(
            update(cases)
            .where(cases.c.card == card, cases.c.state != "resolved")
            .values(state="resolved", expires_at=now + timedelta(days=7))
        )
        status = "revoked"
    elif action == "suspend" and status == "verified":
        status = "suspended"
    elif action == "submit" and status in {"unverified", "failed", "expired"}:
        status = "pending"
        expires = now + timedelta(minutes=5)
    elif action == "check" and status == "pending":
        try:
            passed = (
                demo_provider(tx, user, row.kind, card)
                if provider is None
                else provider(row.kind, card) is True
            )
        except (OSError, ValueError):
            passed = False
        finished = tx.execute(select(func.clock_timestamp())).scalar_one()
        status = "verified" if passed and now <= finished < expires else "failed"
        if status == "failed":
            from backend.app.admin import log

            log(tx, None, "issuer_failure")
        if status == "verified":
            expires = finished + timedelta(days=30)
    else:
        raise Denied
    tx.execute(
        update(cards)
        .where(cards.c.user_id == user, cards.c.id == card)
        .values(status=status, expires_at=expires)
    )

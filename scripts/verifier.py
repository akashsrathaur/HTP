"""Operator-only provisioning by registration order inside a disposable cluster."""

import sys

from sqlalchemy import insert, select

from backend.app.database import engine
from backend.app.registration import preview_only
from backend.app.schema import members, organizations, users
from backend.app.verifier import create_role


def provision(index: int, profile: str = "cedar"):
    from backend.app.claims import PROFILES

    if profile not in PROFILES and profile not in {"reviewer", "risk", "support", "audit"}:
        raise ValueError("Unknown profile")
    preview_only()
    if index < 1:
        raise ValueError("Expected positive registration number")
    with engine().begin() as tx:
        user = tx.execute(
            select(users.c.id)
            .where(users.c.status == "active")
            .order_by(users.c.created_at, users.c.id)
            .limit(1)
            .offset(index - 1)
            .with_for_update()
        ).scalar_one()
        if profile in {"reviewer", "risk", "support", "audit"}:
            from backend.app.organization import designate

            designate(tx, user, profile)
            return
        if tx.scalar(select(members.c.id).where(members.c.user_id == user)):
            raise RuntimeError("Already provisioned")
        org = tx.scalar(
            insert(organizations)
            .values(status="approved", profile_code=profile)
            .returning(organizations.c.id)
        )
        role = create_role(tx, org)
        tx.execute(insert(members).values(organization_id=org, user_id=user, role_id=role, active=True))


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[2] not in {"reviewer", "risk", "support", "audit"}:
        raise SystemExit("Usage: python -m scripts.verifier INDEX reviewer|risk|support|audit")
    provision(int(sys.argv[1]), sys.argv[2])

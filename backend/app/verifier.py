"""Synthetic, member-scoped verification. Access depends on active staff roles."""

from uuid import UUID

from sqlalchemy import func, insert, select
from sqlalchemy.dialects.postgresql import insert as upsert
from sqlalchemy.orm import Session

from backend.app import claims
from backend.app.operations import require_active
from backend.app.passkeys import Denied
from backend.app.schema import members, metadata, permissions, qr, requests, roles

SCAN = "verification.scan"
HISTORY = "verification.history.self"
links = metadata.tables["role_permissions"]
receipts = metadata.tables["verification_receipts"]


PRESETS = {"verifier": (SCAN, HISTORY), "scanner": (SCAN,), "records": (HISTORY,), "owner": ()}


def create_role(tx, org, code="verifier"):
    scopes = PRESETS[code]
    role = tx.scalar(insert(roles).values(organization_id=org, code=code).returning(roles.c.id))
    for scope in scopes:
        tx.execute(upsert(permissions).values(code=scope).on_conflict_do_nothing())
        permission = tx.scalar(select(permissions.c.id).where(permissions.c.code == scope))
        tx.execute(insert(links).values(role_id=role, permission_id=permission))
    return role


def authorize(tx: Session, org: UUID, actor: UUID, scope: str):
    require_active(tx, org, actor)
    if scope not in (SCAN, HISTORY) or not tx.scalar(
        select(members.c.id)
        .join(roles)
        .join(links, links.c.role_id == roles.c.id)
        .join(permissions)
        .where(
            members.c.organization_id == org,
            members.c.id == actor,
            roles.c.code.in_([code for code, scopes in PRESETS.items() if scope in scopes]),
            permissions.c.code == scope,
        )
        .with_for_update(read=True)
    ):
        raise Denied


def history(tx: Session, org: UUID, actor: UUID):
    from backend.app.disposable import binding

    authorize(tx, org, actor, HISTORY)
    profile = claims.profile(tx, org)
    rows = tx.execute(
        select(
            requests, qr.c.binding, receipts.c.id.label("receipt"), receipts.c.created_at.label("completed")
        )
        .select_from(requests)
        .join(qr, qr.c.request_id == requests.c.id)
        .join(receipts, receipts.c.request_id == requests.c.id)
        .where(
            requests.c.organization_id == org,
            requests.c.member_id == actor,
            requests.c.profile_code == profile,
            qr.c.state == "consumed",
            receipts.c.audience == "verifier",
            receipts.c.organization_id == org,
            requests.c.expires_at + claims.RECEIPT_TTL > func.clock_timestamp(),
        )
        .order_by(receipts.c.created_at.desc(), receipts.c.id)
        .limit(20)
    ).all()
    result = []
    for row in rows:
        if binding(row) != row.binding:
            raise Denied
        claims.policy(row.purpose, row.claim)
        result.append(
            {
                **claims.describe(profile, row.claim),
                "completed": row.completed.isoformat(),
                "receipt": str(row.receipt),
                "deleteAt": (row.expires_at + claims.RECEIPT_TTL).isoformat(),
            }
        )
    return result

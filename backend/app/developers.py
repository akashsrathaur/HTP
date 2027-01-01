"""Passkey-gated developer management and database-backed sandbox access."""

import secrets
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import delete, func, insert, select, update

from backend.app import organization as org
from backend.app import schema as s
from backend.app.config import validate_environment
from backend.app.developer_sandbox import Directory, Usage
from backend.app.passkeys import allowed

ACTIONS = {"dev_enroll", "dev_rotate", "dev_revoke", "dev_request"}
REVIEWS = {"dev_approve", "dev_decline"}
d = s.developers.c
now = func.clock_timestamp


def describe(tx, tenant):
    row = tx.execute(
        select(d.review, d.used, (d.digest.is_not(None) & (d.expires_at > now())).label("active")).where(
            d.organization_id == tenant
        )
    ).first()
    return dict(row._mapping) if row else None


def manage(tx, user, action):
    from backend.app.admin import log

    validate_environment()
    allowed(tx, user, False)
    member = org.membership(tx, user)
    org.check(action in ACTIONS and member and member.active and member.code == "owner")
    tenant = member.organization_id
    org.check(
        tx.scalar(select(s.organizations.c.status).where(s.organizations.c.id == tenant).with_for_update())
        == "approved"
    )
    row = tx.execute(select(s.developers).where(d.organization_id == tenant).with_for_update()).first()
    stamp = tx.scalar(select(now()))
    token = None
    if action == "dev_enroll":
        org.check(not row)
        tx.execute(
            insert(s.developers).values(
                organization_id=tenant, user_id=user, used=0, expires_at=stamp, review="none"
            )
        )
    else:
        org.check(row and row.user_id == user)
        stmt = update(s.developers).where(d.id == row.id)
        if action == "dev_rotate":
            token = "htp_test_" + secrets.token_urlsafe(32)
            stmt = stmt.values(digest=Directory._digest(token))
            if row.expires_at <= stamp:
                stmt = stmt.values(expires_at=stamp + timedelta(minutes=15), used=0)
        elif action == "dev_revoke":
            org.check(row.digest)
            stmt = stmt.values(digest=None)
        else:
            org.check(row.review in {"none", "declined"})
            stmt = stmt.values(review="pending")
        tx.execute(stmt)
    log(tx, user, action, tenant)
    return {"stage": "developer", "secret": token} if token else {"stage": "active"}


def decide(tx, tenant, operation, *, apply):
    org.check(operation in REVIEWS)
    org.check(
        tx.scalar(select(s.organizations.c.status).where(s.organizations.c.id == tenant).with_for_update())
        == "approved"
    )
    row = tx.execute(
        select(s.developers).where(d.organization_id == tenant, d.review == "pending").with_for_update()
    ).first()
    org.check(row and tx.scalar(select(s.users.c.status).where(s.users.c.id == row.user_id)) == "active")
    if apply:
        tx.execute(
            update(s.developers)
            .where(d.id == row.id)
            .values(review="approved" if operation == "dev_approve" else "declined")
        )


def suspend(tx, tenant):
    tx.execute(
        delete(s.proposals).where(s.proposals.c.target == tenant, s.proposals.c.operation.in_(REVIEWS))
    )
    tx.execute(update(s.developers).where(d.organization_id == tenant).values(digest=None, review="none"))


class OrganizationDirectory(Directory):
    def __init__(self, pool):
        super().__init__()
        self.pool = pool

    def charge(self, token: str, scope: str) -> Usage:
        validate_environment()
        if scope not in {"status:read", "usage:read", "organization:read"}:
            raise HTTPException(403)
        with self.pool.begin() as tx:
            match = d.digest == self._digest(token)
            account = tx.execute(select(d.user_id, d.organization_id).where(match)).first()
            if not account:
                raise HTTPException(403)
            member = org.membership(tx, account.user_id)
            if not (
                member
                and member.active
                and member.code == "owner"
                and member.organization_id == account.organization_id
            ):
                raise HTTPException(403)
            if (
                tx.scalar(
                    select(s.users.c.status).where(s.users.c.id == account.user_id).with_for_update(read=True)
                )
                != "active"
            ):
                raise HTTPException(403)
            profile = tx.scalar(
                select(s.organizations.c.profile_code)
                .where(
                    s.organizations.c.id == account.organization_id, s.organizations.c.status == "approved"
                )
                .with_for_update(read=True)
            )
            row = tx.execute(select(d.id, d.used, d.expires_at).where(match).with_for_update()).first()
            if not profile or not row or row.expires_at <= tx.scalar(select(now())):
                raise HTTPException(403)
            if row.used >= 100:
                raise HTTPException(429)
            tx.execute(update(s.developers).where(d.id == row.id).values(used=d.used + 1))
            return Usage(used=row.used + 1, limit=100, profile=profile)

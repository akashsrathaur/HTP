"""Internal, synthetic-only commands. Callers own the enclosing transaction."""

from datetime import timedelta
from hashlib import sha256
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from backend.app.schema import commands, jobs, members, metadata, organizations, requests, users


class Page(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0, le=10000)


class RetryConflict(ValueError):
    """Key reused with a different body or after expiry."""


def require_active(session: Session, tenant: UUID, actor: UUID) -> None:
    stmt = (
        select(members.c.id)
        .join(organizations, organizations.c.id == members.c.organization_id)
        .join(users, users.c.id == members.c.user_id)
        .where(
            members.c.organization_id == tenant,
            members.c.id == actor,
            members.c.active,
            users.c.status == "active",
            organizations.c.status == "approved",
        )
        .with_for_update(read=True)
    )
    if session.scalar(stmt) is None:
        raise PermissionError("Inactive membership")


def request_ids(session: Session, tenant: UUID, actor: UUID, page: Page) -> list[UUID]:
    require_active(session, tenant, actor)
    return list(
        session.scalars(
            select(requests.c.id)
            .where(requests.c.organization_id == tenant, requests.c.member_id == actor)
            .order_by(requests.c.created_at, requests.c.id)
            .offset(page.offset)
            .limit(page.limit)
        )
    )


def submit_probe(session: Session, tenant: UUID, actor: UUID, key: UUID, sample_id: UUID) -> UUID:
    """Queue one synthetic audit event per scoped retry key. No personal input."""
    require_active(session, tenant, actor)
    scope = {"organization_id": tenant, "member_id": actor, "operation": "synthetic_probe", "retry_key": key}
    digest = sha256(sample_id.bytes).digest()
    command = session.scalar(
        insert(commands)
        .values(**scope, fingerprint=digest, expires_at=func.now() + timedelta(days=1))
        .on_conflict_do_nothing(index_elements=list(scope))
        .returning(commands.c.id)
    )
    if command is not None:
        session.execute(insert(jobs).values(command_id=command))
        return command
    prior = session.scalar(
        select(commands.c.id)
        .filter_by(**scope)
        .where(commands.c.fingerprint == digest, commands.c.expires_at > func.now())
    )
    if prior is None:
        raise RetryConflict
    return prior


def work_once(session: Session) -> bool:
    """Claim a queued item and commit its local effect atomically with completion."""
    job = session.execute(
        select(jobs.c.id, commands.c.organization_id)
        .join(commands)
        .where(jobs.c.completed_at.is_(None), commands.c.operation == "synthetic_probe")
        .order_by(jobs.c.created_at, jobs.c.id)
        .limit(1)
        .with_for_update(of=jobs, skip_locked=True)
    ).first()
    if job is None:
        return False
    session.execute(
        insert(metadata.tables["audit_events"]).values(
            organization_id=job.organization_id,
            event_code="synthetic_probe",
            expires_at=func.now() + timedelta(days=7),
        )
    )
    session.execute(
        update(jobs).where(jobs.c.id == job.id).values(completed_at=func.now(), attempts=jobs.c.attempts + 1)
    )
    return True

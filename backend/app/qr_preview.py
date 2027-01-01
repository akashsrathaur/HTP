"""Scoped loopback QR endpoints. Only the synthetic account app mounts these."""

from collections import deque
from threading import Lock
from time import monotonic
from uuid import UUID

from fastapi import HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from backend.app import claims, consent, verifier
from backend.app import disposable as d
from backend.app.account import SESSION, account_session, require
from backend.app.registration import preview_only
from backend.app.schema import members, qr, released


class QRCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    action: str = Field(pattern="^[a-z_]{2,18}$")
    target: UUID | None = Field(default=None, strict=False)
    retry: UUID | None = Field(default=None, strict=False)
    claim: str = Field(default=claims.DEFAULT, max_length=40)
    reference: str = Field(default="", max_length=43, repr=False)


def membership(tx, user, scope=verifier.SCAN):
    rows = tx.execute(
        select(members.c.organization_id, members.c.id).where(members.c.user_id == user, members.c.active)
    ).all()
    require(len(rows) == 1)
    org, actor = rows[0]
    verifier.authorize(tx, org, actor, scope)
    return org, actor


def view(tx, user, key, scanner=False):
    row = tx.execute(select(qr).where(qr.c.id == key).with_for_update()).first()
    require(row is not None)
    require(row.expires_at + claims.RECEIPT_TTL > tx.scalar(select(func.clock_timestamp())))
    if scanner:
        org, actor = membership(tx, user)
        request = d.bound(tx, row)
        require((org, actor) == (request.organization_id, request.member_id))
    else:
        require(row.user_id == user)
    state = d.status(tx, row.user_id, key)
    result = {
        "id": str(key),
        "state": state,
        "remaining": max(
            0, int((row.expires_at - tx.scalar(select(func.clock_timestamp()))).total_seconds() * 1000)
        ),
    }
    if row.request_id and state in ("pending", "approved", "consumed"):
        request = d.bound(tx, row)
        consent.policy(request.purpose, request.claim)
        result.update(claims.describe(request.profile_code, request.claim))
        result["deleteAt"] = (request.expires_at + claims.RECEIPT_TTL).isoformat()
        result.update(request=str(request.id), organization=str(request.organization_id))
        if state == "consumed":
            if scanner:
                if claims.profile(tx, request.organization_id) != request.profile_code:
                    raise PermissionError
                cutoff = tx.scalar(select(released.c.expires_at).where(released.c.request_id == request.id))
                remaining = (
                    int((cutoff - tx.scalar(select(func.clock_timestamp()))).total_seconds() * 1000)
                    if cutoff
                    else 0
                )
                if remaining > 0:
                    result["claim"] = consent.validity(tx, request)
                    result["resultMs"] = remaining
            audience = "verifier" if scanner else "wallet"
            result["receipt"] = str(
                tx.execute(
                    select(d.receipts.c.id).where(
                        d.receipts.c.request_id == request.id, d.receipts.c.audience == audience
                    )
                ).scalar_one()
            )
    return result


def execute(tx, user, cmd):
    action, key = cmd.action, cmd.target
    if action == "withdraw":
        require(key is not None)
        consent.withdraw(tx, user, key)
    if action in {"history", "withdraw"}:
        return {"history": consent.history(tx, user)}
    if action == "staff_history":
        org, actor = membership(tx, user, verifier.HISTORY)
        return {"records": verifier.history(tx, org, actor)}
    if action == "access":
        can_read = False
        try:
            membership(tx, user, verifier.HISTORY)
            can_read = True
        except PermissionError:
            pass
        try:
            org, _ = membership(tx, user)
            choices = claims.PROFILES[claims.profile(tx, org)][2]
            return {
                "canRead": can_read,
                "scanner": True,
                "choices": choices,
                "purposes": {key: claims.PURPOSES[key] for key in choices},
            }
        except PermissionError:
            return {"scanner": False, "canRead": can_read}
    if action == "resume":
        matches = tx.scalars(
            select(qr.c.id).where(
                qr.c.user_id == user,
                qr.c.state.in_(("pending", "approved")),
                qr.c.expires_at > func.clock_timestamp(),
            )
        ).all()
        require(len(matches) == 1)
        return view(tx, user, matches[0])
    if action == "scan":
        org, actor = membership(tx, user)
        request_id = d.scan(tx, org, actor, cmd.reference, cmd.claim)
        key = tx.scalar(select(qr.c.id).where(qr.c.request_id == request_id))
        return view(tx, user, key, True)
    require(key is not None)
    if action in ("issue", "refresh"):
        ticket = (d.issue if action == "issue" else d.refresh)(tx, user, key)
        return {**view(tx, user, ticket.id), "reference": ticket.reference}
    if action in ("cancel", "revoke"):
        d.cancel(tx, user, key, revoke=action == "revoke")
    elif action == "reject":
        request_id = tx.scalar(select(qr.c.request_id).where(qr.c.id == key, qr.c.user_id == user))
        d.decide(tx, user, key, request_id, False)
    elif action == "consume":
        org, actor = membership(tx, user)
        require(cmd.retry is not None)
        request_id = tx.scalar(select(qr.c.request_id).where(qr.c.id == key))
        require(request_id is not None)
        d.consume(tx, org, actor, request_id, cmd.retry)
    else:
        require(action in ("status", "watch"))
    return view(tx, user, key, action in ("watch", "consume"))


_guard = Lock()
_hits: deque[float] = deque()


def dispatch_qr(cmd: QRCommand, request: Request) -> dict:
    preview_only()
    with _guard:
        now = monotonic()
        while _hits and _hits[0] < now - 60:
            _hits.popleft()
        if len(_hits) >= 300:
            raise HTTPException(429)
        _hits.append(now)
    try:
        with request.app.state.sessions.begin() as tx:
            user = account_session(tx, request.cookies.get(SESSION, ""))
            result = execute(tx, user, cmd)
        if cmd.action == "scan":
            request.app.state.account.notify_scan(result["id"])
        return result
    except (ValueError, PermissionError, IntegrityError):
        raise HTTPException(403) from None

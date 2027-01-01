"""Restricted synthetic operations. Call after parent and review session verification."""

from datetime import timedelta
from uuid import UUID

from sqlalchemy import delete, func, insert, select, update

from backend.app import developers, wallet
from backend.app import organization as org
from backend.app import schema as s
from backend.app.organization import check
from backend.app.passkeys import allowed

ORG = developers.REVIEWS | {"approve_org", "reject_org", "pause_org", "resume_org"}
RISK = {"freeze", "restore", "clear_device"}
ACTIONS = (
    ORG | RISK | {"verify_org", "accept_change", "deny_change", "start_case", "resolve_case", "incident"}
)
KINDS = {"risk": ("fraud", "credential", "incident"), "support": ("support",)}
now = func.clock_timestamp
RETENTION = timedelta(days=7)


def log(tx, actor, operation, target=None):
    # Journal entries use assignment references, never account IDs.
    if actor is not None:
        actor = tx.scalar(select(s.reviewers.c.id).where(s.reviewers.c.user_id == actor))
    tx.execute(
        insert(s.journal).values(
            actor=actor, operation=operation, target=target, expires_at=now() + RETENTION
        )
    )


def duty(tx, user):
    allowed(tx, user, False)
    role = tx.scalar(
        select(s.reviewers.c.duty).where(s.reviewers.c.user_id == user).with_for_update(read=True)
    )
    check(role in ("risk", "support", "reviewer", "audit") and not org.membership(tx, user))
    return role


def report(tx, user, kind, card=None):
    allowed(tx, user, False)
    check(kind in ("fraud", "support", "credential") and not org.reviewer(tx, user))
    if kind == "credential":
        check(
            card
            and tx.scalar(
                wallet.owned(user)
                .where(s.credentials.c.id == card, s.credentials.c.status == "verified")
                .with_only_columns(s.credentials.c.id)
            )
        )
    else:
        check(not card)
    c = s.cases.c
    check(
        not tx.scalar(
            select(c.id).where(
                c.subject == user, c.kind == kind, c.card == card, c.state != "resolved", live()
            )
        )
    )
    return create(tx, kind, user, card)


def create(tx, kind, user=None, card=None):
    key = tx.scalar(
        insert(s.cases)
        .values(kind=kind, subject=user, card=card, state="open", expires_at=now() + RETENTION)
        .returning(s.cases.c.id)
    )
    log(tx, user, "open_" + kind, key)
    return key


def live():
    c = s.cases.c
    return (c.expires_at > now()) | (c.state == "held")


def status(tx, user):
    c = s.cases.c
    return [
        {"kind": r.kind, "state": r.state}
        for r in tx.execute(
            select(c.kind, c.state).where(c.subject == user, live()).order_by(c.created_at.desc()).limit(8)
        )
    ]


def overview(tx, user):
    role = duty(tx, user)
    log(tx, user, "admin_view")
    data = {"stage": "review", "duty": role}
    if role == "reviewer":
        status = s.organizations.c.status
        data["counts"] = dict(
            tx.execute(select(status, func.count()).where(status != "closed").group_by(status)).all()
        )
    if role in KINDS:
        c = s.cases.c
        data["queue"] = [
            {"id": str(r.id), "kind": r.kind, "state": r.state}
            for r in tx.execute(
                select(c.id, c.kind, c.state)
                .where(c.kind.in_(KINDS[role]), live(), c.state != "resolved")
                .order_by(c.created_at)
                .limit(50)
            )
        ]
    if role in {"reviewer", "risk"}:
        p = s.proposals.c
        rows = tx.execute(
            select(s.proposals)
            .where(p.operation.in_(ORG if role == "reviewer" else RISK), p.expires_at > now())
            .order_by(p.created_at)
            .limit(50)
        )
        data["pending"] = [
            {"id": str(r.id), "operation": r.operation, "target": str(r.target), "mine": r.user_id == user}
            for r in rows
        ]
    j = s.journal.c
    if role == "risk":
        data["holds"] = [
            str(ticket)
            for ticket in tx.scalars(
                select(s.devices.c.risk_ticket)
                .where(s.devices.c.risk_ticket.is_not(None), s.devices.c.revoked_at.is_(None))
                .order_by(s.devices.c.created_at)
                .limit(50)
            )
        ]
        data["denials"] = tx.scalar(
            select(func.count())
            .select_from(s.journal)
            .where(j.operation == "denied", j.created_at > now() - timedelta(minutes=10))
        )
        data["issuerFailures"] = tx.scalar(
            select(func.count())
            .select_from(s.journal)
            .where(j.operation == "issuer_failure", j.created_at > now() - timedelta(hours=1))
        )
        data["provider"] = dict(
            tx.execute(
                select(s.credentials.c.status, func.count())
                .select_from(s.credentials.join(s.providers))
                .where(s.providers.c.code == wallet.ISSUER)
                .group_by(s.credentials.c.status)
            ).all()
        )
    if role == "audit":
        data["history"] = [
            {
                "event": r.operation,
                "at": r.created_at.isoformat(),
                "actor": str(r.actor)[:8] if r.actor else "unknown",
                "target": str(r.target)[:8] if r.target else "",
            }
            for r in tx.execute(
                select(s.journal).where(j.expires_at > now()).order_by(j.created_at.desc(), j.id).limit(50)
            )
        ]
    return data


def case(tx, role, key):
    c = s.cases.c
    row = tx.execute(
        select(s.cases).where(c.id == key, c.kind.in_(KINDS.get(role, ())), live()).with_for_update()
    ).first()
    check(row)
    return row


def hold(tx, key, action, execute):
    row = case(tx, "risk", key)
    freezing = action == "freeze"
    check(row.kind in ("fraud", "credential") and row.state == ("working" if freezing else "held"))
    user = row.subject
    check(
        tx.scalar(select(s.users.c.status).where(s.users.c.id == user).with_for_update())
        == ("active" if freezing or row.card else "suspended")
    )
    check(not org.reviewer(tx, user))
    qr = s.qr.c
    scope = qr.user_id == user
    if row.card:
        card = tx.execute(wallet.owned(user).where(s.credentials.c.id == row.card).with_for_update()).first()
        check(card and card.status == ("verified" if freezing else "suspended"))
        scope = qr.credential_id == row.card
    if not execute:
        return
    if row.card:
        state = "suspended" if freezing else "verified"
        if not freezing and not wallet.demo_provider(tx, user, card.kind, row.card):
            state = "failed"
        tx.execute(update(s.credentials).where(s.credentials.c.id == row.card).values(status=state))
    else:
        tx.execute(
            update(s.users).where(s.users.c.id == user).values(status="suspended" if freezing else "active")
        )
        tx.execute(
            update(s.sessions_table)
            .where(s.sessions_table.c.user_id == user, s.sessions_table.c.revoked_at.is_(None))
            .values(revoked_at=now())
        )
    if freezing and not row.card:
        tx.execute(
            update(s.ceremonies)
            .where(s.ceremonies.c.user_id == user, s.ceremonies.c.consumed_at.is_(None))
            .values(consumed_at=now())
        )
        member = org.membership(tx, user)
        if member:
            if member.code == "owner":
                developers.suspend(tx, member.organization_id)
            org.invalidate(tx, member.organization_id, member.id)
    if freezing:
        tx.execute(
            update(s.qr)
            .where(scope, qr.state.in_(("generated", "pending", "approved")))
            .values(state="revoked")
        )
    tx.execute(
        update(s.cases)
        .where(s.cases.c.id == key)
        .values(state="held" if freezing else "resolved", expires_at=now() + RETENTION)
    )


def review_device(tx, ticket, operators, apply):
    d = s.devices.c
    device = tx.execute(
        select(d.id, d.user_id)
        .where(d.risk_ticket == ticket, d.revoked_at.is_(None), d.trusted)
        .with_for_update()
    ).first()
    check(device and device.user_id not in operators)
    if apply:
        tx.execute(update(s.devices).where(d.id == device.id).values(risk_ticket=None))


def change(tx, user, action, target):
    role = duty(tx, user)
    check(action in ACTIONS)
    if action == "incident":
        check(role == "risk" and not target)
        key = create(tx, "incident")
    else:
        key = UUID(target)
    p = s.proposals.c
    if action in {"accept_change", "deny_change"}:
        item = tx.execute(
            select(s.proposals).where(p.id == key, p.expires_at > now()).with_for_update()
        ).first()
        check(
            item
            and item.user_id != user
            and item.operation in (ORG if role == "reviewer" else RISK if role == "risk" else set())
        )
        if action == "accept_change":
            check(duty(tx, item.user_id) == role)
            if item.operation == "clear_device":
                review_device(tx, item.target, {item.user_id, user}, True)
            elif item.operation in developers.REVIEWS:
                developers.decide(tx, item.target, item.operation, apply=True)
            elif role == "reviewer":
                org.mutate(tx, user, item.operation, str(item.target))
            else:
                hold(tx, item.target, item.operation, True)
            log(tx, user, item.operation, item.target)
        check(tx.scalar(delete(s.proposals).where(p.id == key, p.expires_at > now()).returning(p.id)))
    elif action in ORG | RISK:
        if action in ORG:
            check(role == "reviewer")
            if action in developers.REVIEWS:
                developers.decide(tx, key, action, apply=False)
            else:
                org.review(tx, user, action, key, validate_only=True)
                if action == "pause_org":
                    # A pending API request must never prevent an emergency suspension.
                    tx.execute(
                        delete(s.proposals).where(p.target == key, p.operation.in_(developers.REVIEWS))
                    )
        else:
            check(role == "risk")
            if action == "clear_device":
                review_device(tx, key, {user}, False)
            else:
                hold(tx, key, action, False)
        tx.execute(delete(s.proposals).where(p.target == key, p.expires_at <= now()))
        check(not tx.scalar(select(p.id).where(p.target == key)))
        proposal = tx.scalar(
            insert(s.proposals)
            .values(user_id=user, operation=action, target=key, expires_at=now() + timedelta(minutes=10))
            .returning(p.id)
        )
        log(tx, user, "request_" + action, key)
        log(tx, user, "propose_" + action, proposal)
        return
    elif action == "verify_org":
        check(role == "reviewer")
        org.mutate(tx, user, action, target)
    elif action != "incident":
        row = case(tx, role, key)
        start = action == "start_case"
        check(row.state == ("open" if start else "working"))
        check(not tx.scalar(select(p.id).where(p.target == key, p.expires_at > now())))
        tx.execute(
            update(s.cases)
            .where(s.cases.c.id == key)
            .values(state="working" if start else "resolved", expires_at=now() + RETENTION)
        )

    log(tx, user, action, key)

"""Synthetic registry and passkey-authorized organization administration."""

from datetime import timedelta
from uuid import UUID

from sqlalchemy import delete, func, insert, select, update

from backend.app.claims import PROFILES
from backend.app.passkeys import Denied, allowed
from backend.app.schema import (
    addresses,
    applications,
    invitations,
    members,
    metadata,
    organizations,
    qr,
    requests,
    reviewers,
    roles,
)
from backend.app.verifier import PRESETS, create_role

ACTIONS = {
    "apply_org",
    "verify_org",
    "approve_org",
    "reject_org",
    "pause_org",
    "resume_org",
    "staff_code",
    "invite_staff",
    "cancel_invite",
    "join_staff",
    "decline_invite",
    "pause_staff",
    "resume_staff",
    "role_verifier",
    "role_scanner",
    "role_records",
}
NOW = func.clock_timestamp


def check(condition):
    if not condition:
        raise Denied


def reviewer(tx, user):
    return tx.scalar(select(reviewers.c.id).where(reviewers.c.user_id == user).with_for_update(read=True))


def membership(tx, user):
    return tx.execute(select(members, roles.c.code).join(roles).where(members.c.user_id == user)).first()


def designate(tx, user, duty="reviewer"):
    """Trusted local operator only. No client action or self-assignment."""
    allowed(tx, user, False)
    check(not membership(tx, user))
    from backend.app.admin import log

    check(duty in ("reviewer", "risk", "support", "audit"))
    tx.execute(insert(reviewers).values(user_id=user, duty=duty))
    log(tx, None, "operator_granted_" + duty, reviewer(tx, user))


def info(code):
    check(code in PROFILES)
    name, category, choices = PROFILES[code]
    return {"profile": code, "name": name, "category": category, "choices": choices}


def describe(tx, user):
    allowed(tx, user, False)
    from backend.app import developers

    if reviewer(tx, user):
        rows = tx.execute(
            select(organizations, applications.c.profile_code.label("submitted"), applications.c.verified_at)
            .join(applications)
            .where(organizations.c.status != "closed")
            .order_by(organizations.c.created_at)
        )
        return {
            "mode": "review",
            "reviews": [
                dict(
                    info(r.submitted),
                    id=str(r.id),
                    status=r.status,
                    matched=r.profile_code == r.submitted,
                    verified=r.verified_at is not None,
                    production=(developers.describe(tx, r.id) or {}).get("review"),
                )
                for r in rows
            ],
        }
    member = membership(tx, user)
    if not member:
        inbox = tx.execute(
            select(invitations.c.id, organizations.c.profile_code)
            .join(organizations)
            .where(
                invitations.c.user_id == user,
                invitations.c.status == "pending",
                invitations.c.expires_at > NOW(),
                organizations.c.status == "approved",
            )
        )
        address = tx.scalar(
            select(addresses.c.id).where(addresses.c.user_id == user, addresses.c.expires_at > NOW())
        )
        return {
            "mode": "start",
            "profiles": [info(k) for k in PROFILES],
            "address": str(address) if address else None,
            "inbox": [dict(info(i.profile_code), id=str(i.id)) for i in inbox],
        }
    org = tx.execute(select(organizations).where(organizations.c.id == member.organization_id)).one()
    result = dict(info(org.profile_code), mode=member.code, status=org.status, active=member.active)
    if member.code == "owner" and member.active and org.status == "approved":
        result["developer"] = developers.describe(tx, org.id)
        staff = tx.execute(
            select(members, roles.c.code)
            .join(roles)
            .where(members.c.organization_id == org.id, roles.c.code != "owner")
            .order_by(members.c.created_at)
        )
        result["staff"] = [{"id": str(s.id), "active": s.active, "role": s.code} for s in staff]
        result["sent"] = [
            str(i)
            for i in tx.scalars(
                select(invitations.c.id).where(
                    invitations.c.organization_id == org.id,
                    invitations.c.status == "pending",
                    invitations.c.expires_at > NOW(),
                )
            )
        ]
    return result


def invalidate(tx, org, actor=None):
    scope = select(requests.c.id).where(requests.c.organization_id == org)
    if actor:
        scope = scope.where(requests.c.member_id == actor)
    else:
        tx.execute(
            update(invitations)
            .where(invitations.c.organization_id == org, invitations.c.status == "pending")
            .values(status="cancelled")
        )
    tx.execute(
        update(qr)
        .where(qr.c.request_id.in_(scope), qr.c.state.in_(("approved", "pending")))
        .values(state="revoked")
    )


def review(tx, user, action, key, validate_only=False):
    admin = reviewer(tx, user)
    check(
        admin
        and not membership(tx, user)
        and tx.scalar(select(reviewers.c.duty).where(reviewers.c.id == admin)) == "reviewer"
    )
    record = tx.execute(
        select(applications).where(applications.c.organization_id == key).with_for_update()
    ).first()
    check(record and record.user_id != user)
    org = tx.execute(select(organizations).where(organizations.c.id == key).with_for_update()).first()
    check(org and org.profile_code == record.profile_code and org.profile_code in PROFILES)
    if action == "verify_org":
        check(org.status == "pending" and record.verified_at is None)
        applicant = membership(tx, record.user_id)
        check(
            applicant and applicant.active and applicant.code == "owner" and applicant.organization_id == key
        )
        tx.execute(update(applications).where(applications.c.id == record.id).values(verified_at=NOW()))
        return
    if action in {"approve_org", "resume_org"}:
        check(record.verified_at is not None)
    expected, new = {
        "approve_org": ("pending", "approved"),
        "reject_org": ("pending", "closed"),
        "pause_org": ("approved", "suspended"),
        "resume_org": ("suspended", "approved"),
    }[action]
    check(org.status == expected)
    if validate_only:
        return
    if expected == "pending":
        check(record.reviewer_id is None)
        tx.execute(
            update(applications)
            .where(applications.c.id == record.id)
            .values(reviewer_id=admin, reviewed_at=NOW())
        )
    if new == "suspended":
        from backend.app.developers import suspend

        suspend(tx, key)
        invalidate(tx, key)
    tx.execute(update(organizations).where(organizations.c.id == key).values(status=new))


def role(tx, org, code):
    return tx.execute(
        select(roles.c.id).where(roles.c.organization_id == org, roles.c.code == code)
    ).scalar_one()


def mutate(tx, user, action, target):
    allowed(tx, user, False)
    check(action in ACTIONS)
    if action in {"verify_org", "approve_org", "reject_org", "pause_org", "resume_org"}:
        org = UUID(target)
        review(tx, user, action, org)
    else:
        check(not reviewer(tx, user))
        member = membership(tx, user)
        if action == "apply_org":
            check(not member and target in PROFILES)
            tx.execute(select(func.pg_advisory_xact_lock(701, sorted(PROFILES).index(target))))
            check(
                not tx.scalar(
                    select(applications.c.organization_id)
                    .join(organizations)
                    .where(applications.c.profile_code == target, organizations.c.status != "closed")
                )
            )
            org = tx.scalar(
                insert(organizations)
                .values(profile_code=target, status="pending")
                .returning(organizations.c.id)
            )
            tx.execute(insert(applications).values(user_id=user, organization_id=org, profile_code=target))
            for code in PRESETS:
                create_role(tx, org, code)
            tx.execute(
                insert(members).values(
                    user_id=user, organization_id=org, role_id=role(tx, org, "owner"), active=True
                )
            )
            tx.execute(delete(addresses).where(addresses.c.user_id == user))
        elif action == "staff_code":
            check(not member)
            tx.execute(delete(addresses).where(addresses.c.user_id == user))
            tx.execute(insert(addresses).values(user_id=user, expires_at=NOW() + timedelta(minutes=10)))
            return
        elif action in {"join_staff", "decline_invite"}:
            check(not member)
            key = UUID(target)
            org = tx.scalar(
                select(invitations.c.organization_id).where(
                    invitations.c.user_id == user, invitations.c.id == key
                )
            )
            check(
                org
                and tx.scalar(
                    select(organizations.c.status).where(organizations.c.id == org).with_for_update()
                )
                == "approved"
            )
            join = action == "join_staff"
            check(
                tx.scalar(
                    update(invitations)
                    .where(
                        invitations.c.id == key,
                        invitations.c.user_id == user,
                        invitations.c.organization_id == org,
                        invitations.c.status == "pending",
                        invitations.c.expires_at > NOW(),
                    )
                    .values(status="accepted" if join else "declined")
                    .returning(invitations.c.id)
                )
            )
            if join:
                tx.execute(
                    insert(members).values(
                        user_id=user, organization_id=org, role_id=role(tx, org, "scanner"), active=True
                    )
                )
                tx.execute(delete(addresses).where(addresses.c.user_id == user))
                tx.execute(
                    update(invitations)
                    .where(invitations.c.user_id == user, invitations.c.status == "pending")
                    .values(status="declined")
                )
        else:
            check(member and member.active and member.code == "owner")
            org = member.organization_id
            check(
                tx.scalar(select(organizations.c.status).where(organizations.c.id == org).with_for_update())
                == "approved"
            )
            key = UUID(target)
            if action == "invite_staff":
                recipient = tx.scalar(
                    delete(addresses)
                    .where(addresses.c.id == key, addresses.c.expires_at > NOW())
                    .returning(addresses.c.user_id)
                )
                check(
                    recipient
                    and recipient != user
                    and not membership(tx, recipient)
                    and not reviewer(tx, recipient)
                )
                tx.execute(
                    update(invitations)
                    .where(
                        invitations.c.organization_id == org,
                        invitations.c.user_id == recipient,
                        invitations.c.status == "pending",
                    )
                    .values(status="cancelled")
                )
                tx.execute(
                    insert(invitations).values(
                        organization_id=org,
                        user_id=recipient,
                        status="pending",
                        expires_at=NOW() + timedelta(hours=1),
                    )
                )
            elif action == "cancel_invite":
                check(
                    tx.scalar(
                        update(invitations)
                        .where(
                            invitations.c.organization_id == org,
                            invitations.c.id == key,
                            invitations.c.status == "pending",
                        )
                        .values(status="cancelled")
                        .returning(invitations.c.id)
                    )
                )
            else:
                staff = tx.execute(
                    select(members, roles.c.code)
                    .join(roles)
                    .where(members.c.id == key, members.c.organization_id == org, roles.c.code != "owner")
                    .with_for_update()
                ).first()
                check(staff)
                change = update(members).where(members.c.id == key, members.c.organization_id == org)
                if action.startswith("role_"):
                    code = action[5:]
                    check(staff.active and code in ("scanner", "records", "verifier"))
                    change = change.values(role_id=role(tx, org, code))
                else:
                    check(
                        action in {"pause_staff", "resume_staff"}
                        and staff.active == (action == "pause_staff")
                    )
                    change = change.values(active=action == "resume_staff")
                invalidate(tx, org, key)
                tx.execute(change)
    tx.execute(
        insert(metadata.tables["audit_events"]).values(
            organization_id=org, event_code=action, expires_at=NOW() + timedelta(days=7)
        )
    )

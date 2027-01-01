"""Account-scoped preview export and irreversible closure."""

from sqlalchemy import delete, func, select, update

from backend.app import consent, organization, wallet
from backend.app import schema as s
from backend.app.passkeys import allowed


def export(tx, user):
    allowed(tx, user, False)
    alerts = s.metadata.tables["notifications"]
    return {
        "wallet": [{k: v for k, v in row.items() if k != "id"} for row in wallet.dashboard(tx, user)],
        "decisions": [
            {k: v for k, v in row.items() if k not in {"withdraw", "organization"}}
            for row in consent.history(tx, user)
        ],
        "devices": [
            stamp.isoformat()
            for stamp in tx.scalars(
                select(s.devices.c.created_at).where(
                    s.devices.c.user_id == user, s.devices.c.revoked_at.is_(None)
                )
            )
        ],
        "alerts": list(
            tx.scalars(
                select(alerts.c.template_code).where(
                    alerts.c.user_id == user, alerts.c.expires_at > func.clock_timestamp()
                )
            )
        ),
    }


def erase(tx, user):
    allowed(tx, user, False)
    tx.execute(
        delete(s.proposals).where(
            (s.proposals.c.user_id == user)
            | (s.proposals.c.target.in_(select(s.cases.c.id).where(s.cases.c.subject == user)))
        )
    )
    tx.execute(delete(s.cases).where(s.cases.c.subject == user))
    member = organization.membership(tx, user)
    if member:
        owner = member.code == "owner"
        organization.invalidate(tx, member.organization_id, None if owner else member.id)
        if owner:
            tx.execute(delete(s.developers).where(s.developers.c.user_id == user))
            tx.execute(
                update(s.organizations)
                .where(s.organizations.c.id == member.organization_id)
                .values(status="closed")
            )
        tx.execute(update(s.members).where(s.members.c.user_id == user).values(active=False))
    tx.execute(
        update(s.qr)
        .where(s.qr.c.user_id == user, s.qr.c.state.in_(("generated", "pending", "approved")))
        .values(state="revoked")
    )
    tx.execute(update(s.credentials).where(s.credentials.c.user_id == user).values(status="revoked"))
    tx.execute(
        delete(s.challenges).where(
            s.challenges.c.contact_id.in_(select(s.contacts.c.id).where(s.contacts.c.user_id == user))
        )
    )
    tx.execute(
        delete(s.passkeys).where(
            s.passkeys.c.authenticator_id.in_(
                select(s.authenticators.c.id).where(s.authenticators.c.user_id == user)
            )
        )
    )
    tx.execute(
        delete(s.session_handles).where(
            s.session_handles.c.session_id.in_(
                select(s.sessions_table.c.id).where(s.sessions_table.c.user_id == user)
            )
        )
    )
    for table in (
        s.contacts,
        s.recovery_keys,
        s.profiles,
        s.ceremonies,
        s.addresses,
        s.issuer_fixtures,
        s.invitations,
        s.metadata.tables["notifications"],
        s.authenticators,
        s.sessions_table,
        s.devices,
    ):
        tx.execute(delete(table).where(table.c.user_id == user))
    tx.execute(
        delete(s.credentials).where(
            s.credentials.c.user_id == user, ~s.credentials.c.id.in_(select(s.qr.c.credential_id))
        )
    )
    tx.execute(update(s.users).where(s.users.c.id == user).values(status="closed"))

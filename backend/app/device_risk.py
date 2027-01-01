"""Optional preview synthetic SIM risk veto. No carrier or handset data."""

from enum import Enum, auto
from uuid import UUID, uuid4

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, sessionmaker

from backend.app import admin
from backend.app.passkeys import Denied, allowed
from backend.app.registration import preview_only
from backend.app.schema import devices, qr, sessions_table


class Change(Enum):
    REPLACEMENT = auto()
    SWAP = auto()
    LOST = auto()
    ESIM_TRANSFER = auto()
    SECONDARY_SWAP = auto()


class SyntheticRisk:
    """Trusted test operator only. Only the risk desk can review a held device."""

    def __init__(self, pool: sessionmaker[Session]):
        preview_only()
        self.pool = pool

    def __call__(self, user: UUID, device: UUID) -> bool:
        with self.pool.begin() as tx:
            return (
                tx.scalar(
                    select(devices.c.risk_ticket).where(devices.c.user_id == user, devices.c.id == device)
                )
                is not None
            )

    def report(self, user: UUID, device: UUID, change: Change) -> UUID:
        preview_only()
        if not isinstance(change, Change):
            raise Denied
        with self.pool.begin() as tx:
            allowed(tx, user, False)
            if not tx.scalar(
                select(devices.c.id)
                .where(
                    devices.c.user_id == user,
                    devices.c.id == device,
                    devices.c.trusted,
                    devices.c.revoked_at.is_(None),
                )
                .with_for_update()
            ):
                raise Denied
            tx.execute(
                update(sessions_table)
                .where(
                    sessions_table.c.user_id == user,
                    sessions_table.c.device_id == device,
                    sessions_table.c.revoked_at.is_(None),
                )
                .values(revoked_at=func.clock_timestamp())
            )
            tx.execute(
                update(qr)
                .where(qr.c.user_id == user, qr.c.state.in_(("generated", "pending", "approved")))
                .values(state="revoked")
            )
            ticket = uuid4()
            tx.execute(update(devices).where(devices.c.id == device).values(risk_ticket=ticket))
            admin.log(tx, None, "sim_" + change.name.lower(), ticket)
        return ticket

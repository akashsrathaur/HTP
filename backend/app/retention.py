"""Delete expired preview records in bounded batches. Reads enforce deadlines independently."""

import asyncio

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import SQLAlchemyError

from backend.app import schema as s
from backend.app.claims import RECEIPT_TTL
from backend.app.schema import consents, grants, metadata, qr, released, requests


def purge(tx):
    now = func.clock_timestamp()
    expired = (
        select(s.developers.c.id)
        .where(s.developers.c.expires_at <= now, s.developers.c.digest.is_not(None))
        .limit(200)
        .with_for_update(skip_locked=True)
    )
    tx.execute(update(s.developers).where(s.developers.c.id.in_(expired)).values(digest=None))
    for table in (
        s.proposals,
        s.journal,
        s.cases,
        released,
        s.addresses,
        s.ceremonies,
        metadata.tables["risk_events"],
        metadata.tables["notifications"],
        metadata.tables["audit_events"],
    ):
        stale = (
            select(table.c.id).where(table.c.expires_at <= now).limit(200).with_for_update(skip_locked=True)
        )
        if table is s.cases:
            stale = stale.where(table.c.state != "held")
        tx.execute(delete(table).where(table.c.id.in_(stale)))
    rows = tx.execute(
        select(qr.c.id, qr.c.request_id)
        .where(qr.c.expires_at + RECEIPT_TTL <= now)
        .limit(200)
        .with_for_update(skip_locked=True)
    ).all()
    if rows:
        keys = [r.request_id for r in rows if r.request_id]
        for table in (
            released,
            metadata.tables["verification_receipts"],
            grants,
            consents,
        ):
            tx.execute(delete(table).where(table.c.request_id.in_(keys)))
        tx.execute(delete(qr).where(qr.c.id.in_([r.id for r in rows])))
        tx.execute(delete(requests).where(requests.c.id.in_(keys)))


async def sweep(pool):
    def batch():
        with pool.begin() as tx:
            purge(tx)

    while True:
        try:
            await asyncio.to_thread(batch)
        except SQLAlchemyError:
            import logging

            logging.getLogger("htp.retention").error("Preview retention retry scheduled")
        await asyncio.sleep(30)

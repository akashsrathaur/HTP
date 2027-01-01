"""Internal contact proof for isolated preview accounts. No real addresses, SMS or sessions."""

import hmac
import os
import secrets
from datetime import timedelta
from typing import Literal, Protocol
from uuid import UUID, uuid4

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, sessionmaker

from backend.app.database import socket_root
from backend.app.schema import challenges, contacts, users

Channel = Literal["email", "mobile"]


class Delivery(Protocol):
    def deliver(self, channel: Channel, destination: UUID, code: str) -> None: ...


class Unavailable(ValueError):
    """Use the same failure for a missing, throttled, verified or suspended destination."""


def preview_only() -> None:
    if os.getenv("HTP_ENV") != "preview" or os.getenv("HTP_SYNTHETIC_AUTH") != "enabled":
        raise RuntimeError("Synthetic contact verification is disabled")
    socket_root()


class Registration:
    def __init__(self, pool: sessionmaker[Session], delivery: Delivery) -> None:
        preview_only()
        self.pool = pool
        self.delivery = delivery
        self._key = secrets.token_bytes(32)

    def start(self, email: UUID, mobile: UUID) -> UUID:
        preview_only()
        if not isinstance(email, UUID) or not isinstance(mobile, UUID) or email == mobile:
            raise Unavailable
        with self.pool.begin() as tx:
            user = uuid4()
            tx.execute(insert(users).values(id=user, status="pending"))
            for channel, alias in (("email", email), ("mobile", mobile)):
                result = tx.scalar(
                    insert(contacts)
                    .values(user_id=user, channel=channel, destination=alias)
                    .on_conflict_do_nothing()
                    .returning(contacts.c.id)
                )
                if result is None:
                    raise Unavailable
        return user

    def _tag(self, challenge: UUID, code: str) -> bytes:
        return hmac.digest(self._key, challenge.bytes + code.encode("ascii"), "sha256")

    def issue(self, user: UUID, channel: Channel) -> UUID:
        preview_only()
        with self.pool.begin() as tx:
            contact = tx.execute(
                select(contacts.c.id, contacts.c.destination)
                .join(users)
                .where(
                    users.c.status == "pending",
                    contacts.c.user_id == user,
                    contacts.c.channel == channel,
                    contacts.c.verified_at.is_(None),
                )
                .with_for_update()
            ).first()
            if contact is None:
                raise Unavailable
            now = tx.execute(select(func.clock_timestamp())).scalar_one()
            recent = (
                tx.execute(
                    select(challenges.c.created_at).where(
                        challenges.c.contact_id == contact.id,
                        challenges.c.created_at > now - timedelta(minutes=15),
                    )
                )
                .scalars()
                .all()
            )
            if len(recent) >= 3 or any(t > now - timedelta(seconds=30) for t in recent):
                raise Unavailable
            tx.execute(
                update(challenges)
                .where(challenges.c.contact_id == contact.id, challenges.c.verifier.is_not(None))
                .values(verifier=None)
            )
            challenge = uuid4()
            code = f"{secrets.randbelow(100_000_000):08d}"
            tx.execute(
                insert(challenges).values(
                    id=challenge,
                    contact_id=contact.id,
                    created_at=now,
                    expires_at=now + timedelta(minutes=5),
                    verifier=self._tag(challenge, code),
                )
            )
            destination = contact.destination
        # Delivery never runs under a database lock. Failure invalidates this challenge.
        try:
            self.delivery.deliver(channel, destination, code)
        except OSError:
            with self.pool.begin() as tx:
                tx.execute(update(challenges).where(challenges.c.id == challenge).values(verifier=None))
            raise Unavailable from None
        return challenge

    def verify(self, user: UUID, channel: Channel, challenge: UUID, code: str) -> bool:
        preview_only()
        with self.pool.begin() as tx:
            contact = tx.scalar(
                select(contacts.c.id)
                .join(users)
                .where(
                    users.c.status == "pending",
                    contacts.c.user_id == user,
                    contacts.c.channel == channel,
                    contacts.c.verified_at.is_(None),
                )
                .with_for_update()
            )
            if contact is None:
                return False
            row = tx.execute(
                select(challenges)
                .where(
                    challenges.c.id == challenge,
                    challenges.c.contact_id == contact,
                    challenges.c.verifier.is_not(None),
                )
                .with_for_update()
            ).first()
            if row is None:
                return False
            now = tx.execute(select(func.clock_timestamp())).scalar_one()
            match = (
                isinstance(code, str)
                and len(code) == 8
                and code.isascii()
                and code.isdigit()
                and hmac.compare_digest(row.verifier, self._tag(challenge, code))
            )
            expired = not row.created_at <= now < row.expires_at
            attempts = row.attempts + 1
            tx.execute(
                update(challenges)
                .where(challenges.c.id == challenge)
                .values(
                    attempts=attempts, verifier=None if match or expired or attempts >= 5 else row.verifier
                )
            )
            if expired or not match:
                return False
            tx.execute(update(contacts).where(contacts.c.id == contact).values(verified_at=now))
            return True

    def contacts_ready(self, user: UUID) -> bool:
        preview_only()
        with self.pool.begin() as tx:
            return (
                tx.scalar(
                    select(func.count())
                    .select_from(contacts)
                    .join(users)
                    .where(
                        users.c.status == "pending",
                        contacts.c.user_id == user,
                        contacts.c.verified_at.is_not(None),
                    )
                )
                == 2
            )


class SyntheticInbox:
    """Single-process test adapter. No filesystem, network or public lookup route."""

    def __init__(self) -> None:
        preview_only()
        self._items: dict[tuple[Channel, UUID], str] = {}

    def deliver(self, channel: Channel, destination: UUID, code: str) -> None:
        preview_only()
        self._items[channel, destination] = code

    def take(self, channel: Channel, destination: UUID) -> str:
        preview_only()
        return self._items.pop((channel, destination))

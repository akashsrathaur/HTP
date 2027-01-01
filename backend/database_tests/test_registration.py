import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from unittest.mock import patch
from uuid import UUID, uuid4

from sqlalchemy import func, select, update

from backend.app.database import engine, sessions
from backend.app.registration import Channel, Registration, SyntheticInbox, Unavailable
from backend.app.schema import challenges, users


class BrokenAdapter:
    def deliver(self, channel: Channel, destination: UUID, code: str) -> None:
        raise OSError("synthetic delivery unavailable")


class RegistrationTests(unittest.TestCase):
    def setUp(self) -> None:
        patcher = patch.dict(os.environ, {"HTP_ENV": "preview", "HTP_SYNTHETIC_AUTH": "enabled"})
        patcher.start()
        self.addCleanup(patcher.stop)
        db = engine()
        self.addCleanup(db.dispose)
        self.pool = sessions(db)
        self.inbox = SyntheticInbox()
        self.auth = Registration(self.pool, self.inbox)
        self.email, self.mobile = uuid4(), uuid4()
        self.uid = self.auth.start(self.email, self.mobile)

    def test_both_contacts_and_replay(self) -> None:
        self.assertFalse(self.auth.contacts_ready(self.uid))
        challenge = self.auth.issue(self.uid, "email")
        code = self.inbox.take("email", self.email)
        self.assertFalse(self.auth.verify(self.uid, "mobile", challenge, code))
        self.assertFalse(self.auth.verify(self.auth.start(uuid4(), uuid4()), "email", challenge, code))
        self.assertTrue(self.auth.verify(self.uid, "email", challenge, code))
        self.assertFalse(self.auth.verify(self.uid, "email", challenge, code))
        self.assertFalse(self.auth.contacts_ready(self.uid))
        sms = self.auth.issue(self.uid, "mobile")
        self.assertTrue(self.auth.verify(self.uid, "mobile", sms, self.inbox.take("mobile", self.mobile)))
        self.assertTrue(self.auth.contacts_ready(self.uid))
        with self.pool.begin() as tx:
            self.assertEqual(tx.scalar(select(users.c.status).where(users.c.id == self.uid)), "pending")

    def test_simultaneous_redemption(self) -> None:
        cid = self.auth.issue(self.uid, "email")
        code = self.inbox.take("email", self.email)
        with ThreadPoolExecutor(6) as pool:
            self.assertEqual(
                sum(pool.map(lambda _: self.auth.verify(self.uid, "email", cid, code), range(10))), 1
            )

    def test_limits(self) -> None:
        challenge = self.auth.issue(self.uid, "email")
        code = self.inbox.take("email", self.email)
        with self.assertRaises(Unavailable):
            self.auth.issue(self.uid, "email")
        for bad in ("", " ", "१२३४५६७८", "123456789", "invalid"):
            self.assertFalse(self.auth.verify(self.uid, "email", challenge, bad))
        self.assertFalse(self.auth.verify(self.uid, "email", challenge, code))
        for _ in range(2):
            self.age(challenge, 31)
            challenge = self.auth.issue(self.uid, "email")
        self.age(challenge, 31)
        with self.assertRaises(Unavailable):
            self.auth.issue(self.uid, "email")

    def age(self, cid: UUID, seconds: int) -> None:
        delta = timedelta(seconds=seconds)
        with self.pool.begin() as tx:
            tx.execute(
                update(challenges)
                .where(challenges.c.id == cid)
                .values(
                    created_at=challenges.c.created_at - delta, expires_at=challenges.c.expires_at - delta
                )
            )

    def test_replacement_and_expiration(self) -> None:
        first = self.auth.issue(self.uid, "email")
        previous = self.inbox.take("email", self.email)
        self.age(first, 31)
        current = self.auth.issue(self.uid, "email")
        self.assertFalse(self.auth.verify(self.uid, "email", first, previous))
        self.age(current, 301)
        self.assertFalse(self.auth.verify(self.uid, "email", current, self.inbox.take("email", self.email)))

    def test_delivery_failure(self) -> None:
        self.auth.delivery = BrokenAdapter()
        with self.assertRaises(Unavailable):
            self.auth.issue(self.uid, "mobile")
        with self.pool.begin() as tx:
            from backend.app.schema import contacts

            self.assertEqual(
                tx.scalar(
                    select(func.count())
                    .select_from(challenges)
                    .join(contacts)
                    .where(contacts.c.user_id == self.uid, challenges.c.verifier.is_not(None))
                ),
                0,
            )

    def test_duplicate_and_suspension(self) -> None:
        with self.assertRaises(Unavailable):
            self.auth.start(uuid4(), self.mobile)
        cid = self.auth.issue(self.uid, "email")
        with self.pool.begin() as tx:
            tx.execute(update(users).where(users.c.id == self.uid).values(status="suspended"))
        self.assertFalse(self.auth.verify(self.uid, "email", cid, self.inbox.take("email", self.email)))
        with self.assertRaises(Unavailable):
            self.auth.issue(self.uid, "mobile")

    def test_fail_closed(self) -> None:
        for overrides in ({"HTP_ENV": "production"}, {"HTP_ENV": ""}, {"HTP_SYNTHETIC_AUTH": ""}):
            with patch.dict(os.environ, overrides):
                with self.assertRaises(RuntimeError):
                    self.auth.issue(self.uid, "email")
                with self.assertRaises(RuntimeError):
                    SyntheticInbox()

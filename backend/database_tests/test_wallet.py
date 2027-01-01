from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from unittest import TestCase

from sqlalchemy import insert, update

from backend.app.database import engine, sessions
from backend.app.passkeys import Denied
from backend.app.schema import credentials, issuer_fixtures, users
from backend.app.wallet import KINDS, dashboard, enroll, operate


class WalletTests(TestCase):
    def setUp(self):
        db = engine()
        self.addCleanup(db.dispose)
        self.pool = sessions(db)
        with self.pool.begin() as tx:
            self.actor, self.other = tx.scalars(
                insert(users).returning(users.c.id), [{"status": "active"}] * 2
            )

    def test_lifecycle(self):
        with self.pool.begin() as tx:
            for kind in KINDS:
                card = enroll(tx, self.actor, kind)
                for action in ("claim", "check"):
                    self.assertRaises(Denied, operate, tx, self.actor, card, action)
                operate(tx, self.actor, card, "submit")
                self.assertRaises(Denied, operate, tx, self.actor, card, "claim")
                operate(tx, self.actor, card, "check")
                operate(tx, self.actor, card, "claim")
                for action in ("claim", "retire", "submit", "check"):
                    self.assertRaises(Denied, operate, tx, self.other, card, action)
                operate(tx, self.actor, card, "suspend")
                self.assertRaises(Denied, operate, tx, self.actor, card, "claim")
                operate(tx, self.actor, card, "retire")
                for action in ("submit", "claim", "check"):
                    self.assertRaises(Denied, operate, tx, self.actor, card, action)
            self.assertEqual(dashboard(tx, self.other), [])
            self.assertEqual([c["status"] for c in dashboard(tx, self.actor)], ["revoked"] * 5)

    def test_renewal_and_failure(self):
        def timeout(*args):
            raise TimeoutError

        with self.pool.begin() as tx:
            card = enroll(tx, self.actor, "pan")
            for provider in (timeout, lambda *_: "true", lambda *_: False):
                operate(tx, self.actor, card, "submit")
                operate(tx, self.actor, card, "check", provider)
                self.assertEqual(dashboard(tx, self.actor)[0]["status"], "failed")
                self.assertRaises(Denied, operate, tx, self.actor, card, "claim")
            operate(tx, self.actor, card, "submit")
            operate(tx, self.actor, card, "check")
            now = datetime.now(UTC)
            tx.execute(
                update(credentials)
                .where(credentials.c.id == card)
                .values(created_at=now - timedelta(days=31), expires_at=now)
            )
            self.assertEqual(dashboard(tx, self.actor)[0]["status"], "expired")
            self.assertRaises(Denied, operate, tx, self.actor, card, "claim")
            operate(tx, self.actor, card, "submit")
            operate(tx, self.actor, card, "check")
            operate(tx, self.actor, card, "claim")
            tx.execute(update(users).where(users.c.id == self.actor).values(status="suspended"))
            self.assertRaises(Denied, operate, tx, self.actor, card, "claim")

    def test_issuer_denial(self):
        with self.pool.begin() as tx:
            card = enroll(tx, self.actor, "aadhaar")
            tx.execute(
                update(issuer_fixtures).where(issuer_fixtures.c.credential_id == card).values(approved=False)
            )
            operate(tx, self.actor, card, "submit")
            operate(tx, self.actor, card, "check")
            self.assertEqual(dashboard(tx, self.actor)[0]["status"], "failed")
            self.assertRaises(Denied, operate, tx, self.actor, card, "claim")

    def test_parallel(self):
        def attempt(_):
            with self.pool.begin() as tx:
                try:
                    enroll(tx, self.actor, "passport")
                except Denied:
                    return False
                return True

        with ThreadPoolExecutor(5) as workers:
            self.assertEqual(sum(workers.map(attempt, range(5))), 1)

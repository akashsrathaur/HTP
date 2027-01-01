from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from unittest import TestCase

from sqlalchemy import select, update

from backend.app import admin as a
from backend.app import disposable, organization, retention, wallet
from backend.app import schema as s
from backend.app.database import engine, sessions
from backend.app.passkeys import Passkeys
from backend.database_tests.test_postgres import add


class DeskTests(TestCase):
    def setUp(self):
        db = engine()
        self.addCleanup(db.dispose)
        self.pool = sessions(db)
        with self.pool.begin() as tx:
            self.user = add(tx, "users", status="active")
            self.first, self.second, self.third, self.support, self.audit = [
                add(tx, "users", status="active") for _ in range(5)
            ]
            for actor, role in zip(
                (self.first, self.second, self.third, self.support, self.audit),
                ("risk", "risk", "risk", "support", "audit"),
                strict=True,
            ):
                organization.designate(tx, actor, role)
            self.card = wallet.enroll(tx, self.user, "passport")
            for op in ("submit", "check"):
                wallet.operate(tx, self.user, self.card, op)
            self.ticket = disposable.issue(tx, self.user, self.card)
            device = add(tx, "devices", user_id=self.user, trusted=True)
            self.token = Passkeys.new_session(tx, self.user, device)

    def propose(self, tx, key, action):
        a.change(tx, self.first, action, str(key))
        return str(tx.scalar(select(s.proposals.c.id).where(s.proposals.c.target == key)))

    def test_roles(self):
        with self.pool.begin() as tx:
            ticket = str(a.report(tx, self.user, "support"))
            self.assertRaises(PermissionError, a.report, tx, self.user, "support")
            self.assertRaises(PermissionError, a.overview, tx, self.user)
            self.assertRaises(PermissionError, a.change, tx, self.first, "start_case", ticket)
            self.assertRaises(PermissionError, a.change, tx, self.support, "incident", "")
            self.assertRaises(PermissionError, a.change, tx, self.audit, "start_case", ticket)
            a.change(tx, self.support, "start_case", ticket)
            self.assertRaises(PermissionError, a.change, tx, self.support, "freeze", ticket)
            a.change(tx, self.support, "resolve_case", ticket)
            self.assertEqual(a.status(tx, self.user)[0]["state"], "resolved")
            a.change(tx, self.first, "incident", "")
            risk = a.overview(tx, self.first)
            self.assertNotIn(str(self.user), str(risk))
            self.assertNotIn("history", risk)
            self.assertNotIn("provider", a.overview(tx, self.support))
            self.assertGreater(risk["provider"]["verified"], 0)
            history = a.overview(tx, self.audit)
            self.assertIn("resolve_case", str(history))
            self.assertNotIn("queue", history)

    def test_freeze_race(self):
        with self.pool.begin() as tx:
            key = a.report(tx, self.user, "fraud")
            a.change(tx, self.first, "start_case", str(key))
            proposal = self.propose(tx, key, "freeze")
            self.assertRaises(PermissionError, a.change, tx, self.first, "accept_change", proposal)
            self.assertRaises(PermissionError, a.change, tx, self.support, "accept_change", proposal)
            self.assertEqual(Passkeys._resolve(tx, self.token), self.user)

        def approve(actor):
            try:
                with self.pool.begin() as tx:
                    a.change(tx, actor, "accept_change", proposal)
                return True
            except PermissionError:
                return False

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(approve, (self.second, self.third))), 1)
        with self.pool.begin() as tx:
            self.assertRaises(PermissionError, Passkeys._resolve, tx, self.token)
            self.assertRaises(PermissionError, wallet.dashboard, tx, self.user)
            a.change(tx, self.second, "accept_change", self.propose(tx, key, "restore"))
            self.assertEqual(wallet.dashboard(tx, self.user)[0]["status"], "verified")
            self.assertRaises(PermissionError, Passkeys._resolve, tx, self.token)
            self.assertEqual(tx.scalar(select(s.qr.c.state).where(s.qr.c.id == self.ticket.id)), "revoked")

    def test_card_expiry_and_revocation(self):
        with self.pool.begin() as tx:
            key = a.report(tx, self.user, "credential", self.card)
            a.change(tx, self.first, "start_case", str(key))
            proposal = self.propose(tx, key, "freeze")
            old = datetime.now(UTC) - timedelta(days=1)
            tx.execute(
                update(s.proposals)
                .where(s.proposals.c.target == key)
                .values(created_at=old, expires_at=old + timedelta(minutes=10))
            )
            self.assertRaises(PermissionError, a.change, tx, self.second, "accept_change", proposal)
            retention.purge(tx)
            proposal = self.propose(tx, key, "freeze")
            tx.execute(update(s.reviewers).where(s.reviewers.c.user_id == self.first).values(duty="support"))
            self.assertRaises(PermissionError, a.change, tx, self.second, "accept_change", proposal)
            a.change(tx, self.second, "deny_change", proposal)
            tx.execute(update(s.reviewers).where(s.reviewers.c.user_id == self.first).values(duty="risk"))
            a.change(tx, self.second, "accept_change", self.propose(tx, key, "freeze"))
            self.assertEqual(wallet.dashboard(tx, self.user)[0]["status"], "suspended")
            self.assertRaises(PermissionError, disposable.issue, tx, self.user, self.card)
            a.change(tx, self.second, "accept_change", self.propose(tx, key, "restore"))
            self.assertEqual(wallet.dashboard(tx, self.user)[0]["status"], "verified")
            self.assertEqual(tx.scalar(select(s.qr.c.state).where(s.qr.c.id == self.ticket.id)), "revoked")

    def test_audit_retention_and_monitoring(self):
        with self.pool.begin() as tx:
            for _ in range(3):
                a.log(tx, self.user, "denied")
            a.log(tx, self.first, "admin_end")
            a.log(tx, None, "issuer_failure")
            signals = a.overview(tx, self.first)
            self.assertGreaterEqual(signals["denials"], 3)
            self.assertGreaterEqual(signals["issuerFailures"], 1)
            j = s.journal.c
            self.assertIsNone(tx.scalar(select(j.id).where(j.actor.in_([self.first, self.user]))))
            assignment = organization.reviewer(tx, self.first)
            key = tx.scalar(select(j.id).where(j.actor == assignment, j.operation == "admin_end"))
            self.assertIsNotNone(key)
            old = datetime.now(UTC) - timedelta(days=8)
            tx.execute(
                update(s.journal)
                .where(j.id == key)
                .values(created_at=old, expires_at=old + timedelta(days=7))
            )
            retention.purge(tx)
            self.assertIsNone(tx.scalar(select(j.id).where(j.id == key)))

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from unittest import TestCase
from uuid import uuid4

from sqlalchemy import func, select, update

from backend.app import disposable as d
from backend.app import verifier, wallet
from backend.app.database import engine, sessions
from backend.app.schema import grants, organizations, qr, requests
from backend.database_tests.test_postgres import add


class DisposableTests(TestCase):
    def setUp(self):
        db = engine()
        self.addCleanup(db.dispose)
        self.pool = sessions(db)
        with self.pool.begin() as tx:
            self.owner = add(tx, "users", status="active")
            self.org = add(tx, "organizations", status="approved", profile_code="cedar")
            role = verifier.create_role(tx, self.org)
            self.actor = add(
                tx,
                "organization_members",
                user_id=add(tx, "users", status="active"),
                organization_id=self.org,
                role_id=role,
                active=True,
            )
            self.card = wallet.enroll(tx, self.owner, "passport")
            wallet.operate(tx, self.owner, self.card, "submit")
            wallet.operate(tx, self.owner, self.card, "check")
            self.ticket = d.issue(tx, self.owner, self.card)

    def prepare(self, tx):
        key = d.scan(tx, self.org, self.actor, self.ticket.reference)
        self.assertRaises(PermissionError, d.consume, tx, self.org, self.actor, key, uuid4())
        self.assertIsNone(tx.scalar(select(grants.c.id).where(grants.c.request_id == key)))
        d.decide(tx, self.owner, self.ticket.id, key, True)
        return key

    def test_race(self):
        with self.pool.begin() as tx:
            key = self.prepare(tx)

        def attempt(retry):
            try:
                with self.pool.begin() as tx:
                    return d.consume(tx, self.org, self.actor, key, retry), retry
            except PermissionError:
                return None

        with ThreadPoolExecutor(8) as workers:
            winners = [v for v in workers.map(attempt, [uuid4() for _ in range(12)]) if v]
        self.assertEqual(len(winners), 1)
        receipt, retry = winners[0]
        self.assertEqual(attempt(retry), (receipt, retry))
        with self.pool.begin() as tx:
            self.assertEqual(
                tx.scalar(select(func.count()).select_from(grants).where(grants.c.request_id == key)), 1
            )
            self.assertRaises(PermissionError, d.cancel, tx, self.owner, self.ticket.id)
            self.assertRaises(PermissionError, d.scan, tx, self.org, self.actor, self.ticket.reference)

    def test_rollback(self):
        with self.pool.begin() as tx:
            key = self.prepare(tx)
        retry = uuid4()
        with self.assertRaises(ConnectionError), self.pool.begin() as tx:
            d.consume(tx, self.org, self.actor, key, retry)
            raise ConnectionError
        with self.pool.begin() as tx:
            self.assertIsNone(tx.scalar(select(grants.c.id).where(grants.c.request_id == key)))
            d.consume(tx, self.org, self.actor, key, retry)

    def test_guards(self):
        with self.pool.begin() as tx:
            self.assertRaises(PermissionError, d.scan, tx, self.org, self.actor, "bad")
            self.assertRaises(PermissionError, d.scan, tx, self.org, uuid4(), self.ticket.reference)
            key = self.prepare(tx)
            for change in (
                update(requests).where(requests.c.id == key).values(purpose="changed"),
                update(organizations).where(organizations.c.id == self.org).values(status="suspended"),
                update(qr)
                .where(qr.c.id == self.ticket.id)
                .values(created_at=datetime.now(UTC) - timedelta(minutes=2), expires_at=datetime.now(UTC)),
            ):
                point = tx.begin_nested()
                tx.execute(change)
                self.assertRaises(PermissionError, d.consume, tx, self.org, self.actor, key, uuid4())
                point.rollback()
            wallet.operate(tx, self.owner, self.card, "retire")
            self.assertRaises(PermissionError, d.consume, tx, self.org, self.actor, key, uuid4())

    def test_denial(self):
        with self.pool.begin() as tx:
            key = d.scan(tx, self.org, self.actor, self.ticket.reference)
            self.assertRaises(PermissionError, d.decide, tx, uuid4(), self.ticket.id, key, True)
            d.decide(tx, self.owner, self.ticket.id, key, False)
            self.assertRaises(PermissionError, d.decide, tx, self.owner, self.ticket.id, key, True)
            for revoke in (False, True):
                other = d.issue(tx, self.owner, self.card)
                d.cancel(tx, self.owner, other.id, revoke=revoke)
                self.assertRaises(PermissionError, d.scan, tx, self.org, self.actor, other.reference)

    def test_refresh_and_expiry(self):
        with self.pool.begin() as tx:
            fresh = d.refresh(tx, self.owner, self.ticket.id)
            self.assertEqual(d.status(tx, self.owner, self.ticket.id), "cancelled")
            self.assertRaises(PermissionError, d.status, tx, uuid4(), fresh.id)
            self.assertRaises(PermissionError, d.scan, tx, self.org, self.actor, self.ticket.reference)
            self.assertEqual(d.status(tx, self.owner, fresh.id), "generated")
            now = datetime.now(UTC)
            tx.execute(
                update(qr)
                .where(qr.c.id == fresh.id)
                .values(created_at=now - timedelta(minutes=2), expires_at=now)
            )
            self.assertRaises(PermissionError, d.scan, tx, self.org, self.actor, fresh.reference)
            self.assertEqual(d.status(tx, self.owner, fresh.id), "expired")

    def test_database_failure(self):
        from sqlalchemy import insert
        from sqlalchemy.exc import IntegrityError

        with self.pool.begin() as tx:
            key = self.prepare(tx)
        with self.assertRaises(IntegrityError), self.pool.begin() as tx:
            tx.execute(
                insert(d.receipts).values(organization_id=self.org, request_id=key, audience="verifier")
            )
            d.consume(tx, self.org, self.actor, key, uuid4())
        with self.pool.begin() as tx:
            self.assertEqual(d.status(tx, self.owner, self.ticket.id), "approved")
            for table in (grants, d.receipts):
                self.assertIsNone(tx.scalar(select(table.c.id).where(table.c.request_id == key)))
            d.consume(tx, self.org, self.actor, key, uuid4())

    def test_changed_claim_and_withdrawal(self):
        with self.pool.begin() as tx:
            key = self.prepare(tx)
            point = tx.begin_nested()
            tx.execute(update(requests).where(requests.c.id == key).values(claim="other"))
            self.assertRaises(PermissionError, d.consume, tx, self.org, self.actor, key, uuid4())
            point.rollback()
            d.cancel(tx, self.owner, self.ticket.id, revoke=True)
            self.assertRaises(PermissionError, d.consume, tx, self.org, self.actor, key, uuid4())

    def test_history_and_policy(self):
        from backend.app import consent
        from backend.app.schema import members

        with self.pool.begin() as tx:
            other = tx.scalar(select(members.c.user_id).where(members.c.id == self.actor))
            key = self.prepare(tx)
            self.assertEqual(consent.history(tx, other), [])
            entry = consent.history(tx, self.owner)[0]
            self.assertIsNone(entry["receipt"])
            self.assertEqual(entry["state"], "approved")
            self.assertRaises(PermissionError, consent.policy, "demo_entry", "age_over_18")
            self.assertRaises(PermissionError, consent.policy, "marketing", "synthetic_credential_valid")
            request = tx.execute(select(requests).where(requests.c.id == key)).one()
            self.assertRaises(PermissionError, consent.validity, tx, request)
            receipt = d.consume(tx, self.org, self.actor, key, uuid4())
            self.assertEqual(consent.validity(tx, request), {"synthetic_credential_valid": True})
            entry = consent.history(tx, self.owner)[0]
            self.assertEqual(entry["state"], "consumed")
            self.assertTrue(entry["receipt"])
            self.assertNotEqual(entry["receipt"], str(receipt))
            self.assertNotIn("credential_id", entry)
            self.assertEqual(consent.history(tx, other), [])

    def test_withdrawal_scope(self):
        from backend.app import consent
        from backend.app.schema import members

        with self.pool.begin() as tx:
            other = tx.scalar(select(members.c.user_id).where(members.c.id == self.actor))
            key = self.prepare(tx)
            self.assertRaises(PermissionError, consent.withdraw, tx, other, self.ticket.id)
            consent.withdraw(tx, self.owner, self.ticket.id)
            self.assertRaises(PermissionError, consent.withdraw, tx, self.owner, self.ticket.id)
            self.assertRaises(PermissionError, d.consume, tx, self.org, self.actor, key, uuid4())
            entry = consent.history(tx, self.owner)[0]
            self.assertEqual(entry["state"], "revoked")
            self.assertIsNone(entry["withdraw"])
            self.assertIsNone(entry["receipt"])

    def test_withdrawal_racing_completion(self):
        from threading import Barrier

        from backend.app import consent

        with self.pool.begin() as tx:
            key = self.prepare(tx)
        gate = Barrier(2, timeout=5)

        def race(withdraw):
            try:
                with self.pool.begin() as tx:
                    gate.wait()
                    if withdraw:
                        consent.withdraw(tx, self.owner, self.ticket.id)
                    else:
                        d.consume(tx, self.org, self.actor, key, uuid4())
                return True
            except PermissionError:
                return False

        with ThreadPoolExecutor(2) as workers:
            withdrawn, consumed = workers.map(race, [True, False])
        self.assertNotEqual(withdrawn, consumed)
        with self.pool.begin() as tx:
            entry = consent.history(tx, self.owner)[0]
            self.assertEqual(entry["state"], "revoked" if withdrawn else "consumed")
            self.assertEqual(bool(entry["receipt"]), consumed)
            self.assertEqual(
                tx.scalar(select(func.count()).select_from(grants).where(grants.c.request_id == key)),
                int(consumed),
            )

    def test_single_claim_profiles(self):
        from backend.app import claims, consent

        for profile, (_, _, choices) in claims.PROFILES.items():
            for claim in choices:
                with self.subTest(claim=claim), self.pool.begin() as tx:
                    tx.execute(
                        update(organizations)
                        .where(organizations.c.id == self.org)
                        .values(profile_code=profile)
                    )
                    ticket = d.issue(tx, self.owner, self.card)
                    key = d.scan(tx, self.org, self.actor, ticket.reference, claim)
                    request = tx.execute(select(requests).where(requests.c.id == key)).one()
                    self.assertRaises(PermissionError, consent.validity, tx, request)
                    d.decide(tx, self.owner, ticket.id, key, True)
                    self.assertRaises(PermissionError, consent.validity, tx, request)
                    d.consume(tx, self.org, self.actor, key, uuid4())
                    value = consent.validity(tx, request)
                    self.assertEqual(list(value), [claim])
                    self.assertNotIn("value", consent.history(tx, self.owner)[0])

    def test_trusted_threshold_and_scope(self):
        from backend.app import consent
        from backend.app.schema import issuer_fixtures

        with self.pool.begin() as tx:
            ref = self.ticket.reference
            for claim in (
                "verified_address",
                "regulated_clearance",
                "age_over_18,verified_name",
                "raw_document",
            ):
                self.assertRaises(PermissionError, d.scan, tx, self.org, self.actor, ref, claim)
            source = update(issuer_fixtures).where(issuer_fixtures.c.credential_id == self.card)
            tx.execute(source.values(evidence_code="demo-basic-v1"))
            self.assertRaises(PermissionError, d.scan, tx, self.org, self.actor, ref, "age_over_18")
            tx.execute(source.values(evidence_code="demo-minor-v1"))
            key = d.scan(tx, self.org, self.actor, ref, "age_over_18")
            d.decide(tx, self.owner, self.ticket.id, key, True)
            point = tx.begin_nested()
            tx.execute(source.values(evidence_code="demo-adult-v1"))
            self.assertRaises(PermissionError, d.consume, tx, self.org, self.actor, key, uuid4())
            point.rollback()
            point = tx.begin_nested()
            tx.execute(
                update(organizations).where(organizations.c.id == self.org).values(profile_code="parcel")
            )
            self.assertRaises(PermissionError, d.consume, tx, self.org, self.actor, key, uuid4())
            point.rollback()
            d.consume(tx, self.org, self.actor, key, uuid4())
            request = tx.execute(select(requests).where(requests.c.id == key)).one()
            self.assertEqual(consent.validity(tx, request), {"age_over_18": False})

    def test_retention_cutoffs(self):
        from backend.app import consent, retention
        from backend.app.schema import released

        with self.pool.begin() as tx:
            key = self.prepare(tx)
            d.consume(tx, self.org, self.actor, key, uuid4())
            request = tx.execute(select(requests).where(requests.c.id == key)).one()
            now = datetime.now(UTC)
            tx.execute(
                update(released)
                .where(released.c.request_id == key)
                .values(created_at=now - timedelta(minutes=6), expires_at=now)
            )
            self.assertEqual(consent.validity(tx, request), {})
            retention.purge(tx)
            self.assertIsNone(tx.scalar(select(released.c.id).where(released.c.request_id == key)))
            self.assertTrue(consent.history(tx, self.owner)[0]["receipt"])
            dates = {"created_at": now - timedelta(days=2), "expires_at": now - timedelta(hours=25)}
            tx.execute(update(qr).where(qr.c.id == self.ticket.id).values(**dates))
            tx.execute(update(requests).where(requests.c.id == key).values(**dates))
            self.assertEqual(consent.history(tx, self.owner), [])
            retention.purge(tx)
            self.assertIsNone(tx.scalar(select(requests.c.id).where(requests.c.id == key)))
            self.assertIsNone(tx.scalar(select(qr.c.id).where(qr.c.id == self.ticket.id)))

    def test_non_attested_document_fails_closed(self):
        from backend.app import consent

        with self.pool.begin() as tx:
            card = wallet.enroll(tx, self.owner, "pan")
            wallet.operate(tx, self.owner, card, "submit")
            wallet.operate(tx, self.owner, card, "check")
            ticket = d.issue(tx, self.owner, card)
            for claim in ("verified_name", "age_over_18"):
                self.assertRaises(PermissionError, d.scan, tx, self.org, self.actor, ticket.reference, claim)
            key = d.scan(tx, self.org, self.actor, ticket.reference)
            d.decide(tx, self.owner, ticket.id, key, False)
            request = tx.execute(select(requests).where(requests.c.id == key)).one()
            self.assertRaises(PermissionError, consent.validity, tx, request)
            self.assertRaises(PermissionError, d.consume, tx, self.org, self.actor, key, uuid4())

    def test_staff_history_isolation(self):
        from sqlalchemy import delete

        from backend.app.schema import members, permissions

        with self.pool.begin() as tx:
            key = self.prepare(tx)
            receipt = d.consume(tx, self.org, self.actor, key, uuid4())
            records = verifier.history(tx, self.org, self.actor)
            self.assertEqual([r["receipt"] for r in records], [str(receipt)])
            self.assertFalse({"user_id", "credential_id", "value", "claim", "member_id"} & records[0].keys())
            role = tx.scalar(select(members.c.role_id).where(members.c.id == self.actor))
            peer = add(
                tx,
                "organization_members",
                organization_id=self.org,
                user_id=add(tx, "users", status="active"),
                role_id=role,
                active=True,
            )
            self.assertEqual(verifier.history(tx, self.org, peer), [])
            foreign = add(tx, "organizations", status="approved", profile_code="cedar")
            self.assertRaises(PermissionError, verifier.history, tx, foreign, self.actor)
            for permission in (verifier.HISTORY, verifier.SCAN):
                point = tx.begin_nested()
                pid = tx.scalar(select(permissions.c.id).where(permissions.c.code == permission))
                tx.execute(
                    delete(verifier.links).where(
                        verifier.links.c.role_id == role, verifier.links.c.permission_id == pid
                    )
                )
                if permission == verifier.HISTORY:
                    self.assertRaises(PermissionError, verifier.history, tx, self.org, self.actor)
                    d.verifier(tx, self.org, self.actor)
                else:
                    self.assertRaises(PermissionError, d.verifier, tx, self.org, self.actor)
                    self.assertEqual(verifier.history(tx, self.org, self.actor), records)
                point.rollback()
            for change in (
                update(organizations).where(organizations.c.id == self.org).values(status="suspended"),
                update(members).where(members.c.id == self.actor).values(active=False),
            ):
                point = tx.begin_nested()
                tx.execute(change)
                self.assertRaises(PermissionError, d.verifier, tx, self.org, self.actor)
                self.assertRaises(PermissionError, verifier.history, tx, self.org, self.actor)
                point.rollback()

    def test_pending_push(self):
        from unittest.mock import patch

        import httpx

        from backend.app.account import Account, Command, Flow, digest
        from backend.app.push import Providers
        from backend.app.schema import devices

        with patch.dict("os.environ", HTP_ENV="preview", HTP_SYNTHETIC_AUTH="enabled"):
            account = Account(self.pool)
            token = uuid4().hex
            bound = digest(uuid4().hex)
            with self.pool.begin() as tx:
                device = add(tx, "devices", user_id=self.owner, trusted=True)
                session = add(
                    tx,
                    "sessions",
                    user_id=self.owner,
                    device_id=device,
                    expires_at=datetime.now(UTC) + timedelta(minutes=10),
                )
                add(tx, "session_handles", session_id=session, digest=bound)
            received: list[bytes] = []

            def accept(request: httpx.Request) -> httpx.Response:
                received.append(request.content)
                return httpx.Response(200)

            account.transport = Providers(apns_bearer="mock", http=httpx.MockTransport(accept))
            account.links[digest(token)] = Flow("mobile", self.owner, bound=bound)
            register = Command(key=token, action="push_on", target="ios", proof="a" * 64)
            expired = uuid4().hex
            account.links[digest(expired)] = Flow("mobile", self.owner, bound=bound, deadline=0)
            self.assertRaises(PermissionError, account.mobile, Command(key=expired, action="status"))
            self.assertNotIn(digest(expired), account.links)
            account.mobile(register)
            ticket = str(self.ticket.id)
            account.notify_scan(ticket)
            self.assertEqual(received, [])
            with self.pool.begin() as tx:
                d.scan(tx, self.org, self.actor, self.ticket.reference)
            account.notify_scan(ticket)
            self.assertEqual(len(received), 1)
            account.mobile(Command(key=token, action="push_off"))
            account.notify_scan(ticket)
            self.assertEqual(len(received), 1)
            account.mobile(register)
            with self.pool.begin() as tx:
                tx.execute(update(devices).where(devices.c.id == device).values(trusted=False))
            account.notify_scan(ticket)
            self.assertEqual(len(received), 1)
            self.assertRaises(PermissionError, account.mobile, register)

    def test_account_erasure_race(self):
        from backend.app import privacy
        from backend.app.schema import users

        with self.pool.begin() as tx:
            key = self.prepare(tx)
            other = add(tx, "users", status="active")
            self.assertEqual(privacy.export(tx, other)["wallet"], [])
            self.assertEqual(len(privacy.export(tx, self.owner)["decisions"]), 1)
            save = tx.begin_nested()
            privacy.erase(tx, self.owner)
            save.rollback()
            self.assertEqual(len(privacy.export(tx, self.owner)["wallet"]), 1)

        def attempt(_):
            try:
                with self.pool.begin() as tx:
                    privacy.erase(tx, self.owner)
                return True
            except PermissionError:
                return False

        with ThreadPoolExecutor(3) as pool:
            self.assertEqual(sum(pool.map(attempt, range(3))), 1)
        with self.pool.begin() as tx:
            self.assertRaises(PermissionError, privacy.export, tx, self.owner)
            self.assertRaises(PermissionError, d.consume, tx, self.org, self.actor, key, uuid4())
            self.assertEqual(tx.scalar(select(users.c.status).where(users.c.id == other)), "active")

    def test_reviewer_session(self):
        from unittest.mock import patch

        from fastapi import Request, Response
        from sqlalchemy import delete

        from backend.app.account import ADMIN, SESSION, Account, Command, Flow, digest
        from backend.app.organization import designate
        from backend.app.passkeys import Passkeys
        from backend.app.schema import reviewers

        with patch.dict("os.environ", HTP_ENV="preview", HTP_SYNTHETIC_AUTH="enabled"):
            account = Account(self.pool)
            with self.pool.begin() as tx:
                designate(tx, self.owner)
                device = add(tx, "devices", user_id=self.owner, trusted=True)
                token = Passkeys.new_session(tx, self.owner, device)
                second = Passkeys.new_session(tx, self.owner, device)

            def read(parent):
                header = f"{SESSION}={parent}; {ADMIN}=sample".encode()
                request = Request({"type": "http", "headers": [(b"cookie", header)]})
                return account.command(Command(action="admin_view"), request, Response())

            grant = Flow("review", self.owner, bound=digest(token))
            account.reviews[digest("sample")] = grant
            self.assertEqual(set(read(token)), {"stage", "counts", "duty", "pending"})
            self.assertRaises(PermissionError, read, second)
            grant.deadline = 0
            self.assertRaises(PermissionError, read, token)
            account.reviews[digest("sample")] = Flow("review", self.owner, bound=digest(token))
            with self.pool.begin() as tx:
                tx.execute(delete(reviewers).where(reviewers.c.user_id == self.owner))
            self.assertRaises(PermissionError, read, token)

    def test_lost_sim_invalidates_sharing(self):
        from unittest.mock import patch

        from backend.app.device_risk import Change, SyntheticRisk
        from backend.app.passkeys import Passkeys

        with patch.dict("os.environ", HTP_ENV="preview", HTP_SYNTHETIC_AUTH="enabled"):
            guard = SyntheticRisk(self.pool)
            with self.pool.begin() as tx:
                request = self.prepare(tx)
                device = add(tx, "devices", user_id=self.owner, trusted=True)
                backup = add(tx, "devices", user_id=self.owner, trusted=True)
                old = Passkeys.new_session(tx, self.owner, device)
                independent = Passkeys.new_session(tx, self.owner, backup)
                other = add(tx, "users", status="active")
            self.assertRaises(PermissionError, guard.report, other, device, Change.LOST)
            ticket = guard.report(self.owner, device, Change.LOST)
            with self.pool.begin() as tx:
                self.assertRaises(PermissionError, Passkeys._resolve, tx, old)
                self.assertEqual(Passkeys._resolve(tx, independent), self.owner)
                self.assertRaises(PermissionError, d.consume, tx, self.org, self.actor, request, uuid4())
            from backend.app import admin
            from backend.database_tests.risk_fixture import propose, reviewers

            with self.pool.begin() as tx:
                first, second = reviewers(tx)
                admin.change(tx, second, "accept_change", propose(tx, first, ticket))
            with self.pool.begin() as tx:
                self.assertRaises(PermissionError, Passkeys._resolve, tx, old)
                self.assertRaises(PermissionError, d.consume, tx, self.org, self.actor, request, uuid4())

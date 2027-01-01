from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from unittest import TestCase

from sqlalchemy import update

from backend.app import organization as o
from backend.app import verifier
from backend.app.database import engine, sessions
from backend.app.schema import addresses, invitations
from backend.database_tests.test_postgres import add


class OrganizationTests(TestCase):
    def setUp(self):
        db = engine()
        self.addCleanup(db.dispose)
        self.pool = sessions(db)
        with self.pool.begin() as tx:
            self.admin, self.owner, self.person, self.other = [
                add(tx, "users", status="active") for _ in range(4)
            ]
            o.designate(tx, self.admin)
            o.mutate(tx, self.owner, "apply_org", "cedar")
            self.org = o.membership(tx, self.owner).organization_id

    def tearDown(self):
        with self.pool.begin() as tx:
            for user in (self.owner, self.other):
                member = o.membership(tx, user)
                if member:
                    tx.execute(
                        update(o.organizations)
                        .where(o.organizations.c.id == member.organization_id)
                        .values(status="closed")
                    )

    def test_reapplication(self):
        with self.pool.begin() as tx:
            o.mutate(tx, self.admin, "reject_org", str(self.org))
            self.assertRaises(PermissionError, o.mutate, tx, self.admin, "verify_org", str(self.org))
            o.mutate(tx, self.other, "apply_org", "cedar")
            self.assertNotEqual(o.membership(tx, self.other).organization_id, self.org)

    def approve(self, tx):
        for action in ("verify_org", "approve_org"):
            o.mutate(tx, self.admin, action, str(self.org))

    def invite(self, tx):
        o.mutate(tx, self.person, "staff_code", "")
        code = o.describe(tx, self.person)["address"]
        o.mutate(tx, self.owner, "invite_staff", code)
        self.assertIsNone(o.describe(tx, self.person)["address"])
        return o.describe(tx, self.person)["inbox"][0]["id"]

    def test_review(self):
        with self.pool.begin() as tx:
            for who, action, target in (
                (self.admin, "apply_org", "parcel"),
                (self.owner, "approve_org", str(self.org)),
                (self.admin, "approve_org", str(self.org)),
                (self.other, "verify_org", str(self.org)),
                (self.other, "apply_org", "other"),
                (self.other, "apply_org", "cedar"),
            ):
                self.assertRaises(PermissionError, o.mutate, tx, who, action, target)
            self.approve(tx)
            self.assertRaises(PermissionError, o.mutate, tx, self.admin, "approve_org", str(self.org))
            self.assertRaises(
                PermissionError,
                verifier.authorize,
                tx,
                self.org,
                o.membership(tx, self.owner).id,
                verifier.SCAN,
            )
            key = self.invite(tx)
            self.assertRaises(PermissionError, o.mutate, tx, self.other, "join_staff", key)
            o.mutate(tx, self.owner, "cancel_invite", key)
            self.assertRaises(PermissionError, o.mutate, tx, self.person, "join_staff", key)
            key = self.invite(tx)
            o.mutate(tx, self.admin, "pause_org", str(self.org))
            self.assertRaises(PermissionError, o.mutate, tx, self.person, "join_staff", key)
            o.mutate(tx, self.admin, "resume_org", str(self.org))
            self.assertRaises(PermissionError, o.mutate, tx, self.person, "join_staff", key)

    def test_concurrent_accept(self):
        with self.pool.begin() as tx:
            self.approve(tx)
            key = self.invite(tx)

        def join(_):
            try:
                with self.pool.begin() as tx:
                    o.mutate(tx, self.person, "join_staff", key)
                return True
            except PermissionError:
                return False

        with ThreadPoolExecutor(4) as workers:
            self.assertEqual(sum(workers.map(join, range(6))), 1)
        with self.pool.begin() as tx:
            member = o.membership(tx, self.person).id
            verifier.authorize(tx, self.org, member, verifier.SCAN)
            self.assertRaises(PermissionError, verifier.authorize, tx, self.org, member, verifier.HISTORY)
            o.mutate(tx, self.other, "apply_org", "parcel")
            foreign = o.membership(tx, self.other).organization_id
            for action in ("verify_org", "approve_org"):
                o.mutate(tx, self.admin, action, str(foreign))
            for who in (self.other, self.person):
                self.assertRaises(PermissionError, o.mutate, tx, who, "role_verifier", str(member))
            o.mutate(tx, self.owner, "role_records", str(member))
            verifier.authorize(tx, self.org, member, verifier.HISTORY)
            self.assertRaises(PermissionError, verifier.authorize, tx, self.org, member, verifier.SCAN)
            o.mutate(tx, self.owner, "pause_staff", str(member))
            self.assertRaises(PermissionError, verifier.history, tx, self.org, member)

    def test_expiry_and_decline(self):
        with self.pool.begin() as tx:
            self.approve(tx)
            o.mutate(tx, self.person, "staff_code", "")
            code = o.describe(tx, self.person)["address"]
            now = datetime.now(UTC)
            for table in (addresses, invitations):
                tx.execute(
                    update(table)
                    .where(table.c.user_id == self.person)
                    .values(created_at=now - timedelta(hours=2), expires_at=now)
                )
                if table is addresses:
                    self.assertRaises(PermissionError, o.mutate, tx, self.owner, "invite_staff", code)
                    key = self.invite(tx)
            self.assertRaises(PermissionError, o.mutate, tx, self.person, "join_staff", key)
            key = self.invite(tx)
            o.mutate(tx, self.person, "decline_invite", key)
            self.assertRaises(PermissionError, o.mutate, tx, self.person, "join_staff", key)

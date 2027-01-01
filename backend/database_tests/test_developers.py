import asyncio
from concurrent.futures import ThreadPoolExecutor
from unittest import TestCase

import httpx
from fastapi import HTTPException
from sqlalchemy import select, update

from backend.app import admin, developers
from backend.app import organization as org
from backend.app import schema as s
from backend.app.database import engine, sessions
from backend.app.developer_sandbox import application
from backend.database_tests.test_postgres import add


class OrganizationAccess(TestCase):
    def setUp(self):
        db = engine()
        self.addCleanup(db.dispose)
        self.pool = sessions(db)
        self.directory = developers.OrganizationDirectory(self.pool)
        with self.pool.begin() as tx:
            self.owner, self.first, self.peer, self.other = [
                add(tx, "users", status="active") for _ in range(4)
            ]
            org.designate(tx, self.first)
            org.designate(tx, self.peer)
            org.mutate(tx, self.owner, "apply_org", "cedar")
            self.tenant = org.membership(tx, self.owner).organization_id
            self.assertRaises(PermissionError, developers.manage, tx, self.owner, "dev_enroll")
            for action in ("verify_org", "approve_org"):
                org.mutate(tx, self.first, action, str(self.tenant))
            developers.manage(tx, self.owner, "dev_enroll")
            self.key = developers.manage(tx, self.owner, "dev_rotate")["secret"]

    def tearDown(self):
        with self.pool.begin() as tx:
            tx.execute(
                update(s.organizations).where(s.organizations.c.id == self.tenant).values(status="closed")
            )

    def test_organization_access(self):
        async def check():
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=application(self.directory)),
                base_url="https://sandbox.invalid",
            ) as client:
                headers = {"Authorization": "Bearer " + self.key}
                response = await client.get("/v1/organization", headers=headers)
                self.assertEqual(
                    response.json(), {"environment": "sandbox", "version": "v1", "profile": "cedar"}
                )
                self.assertEqual(
                    (await client.get("/v1/organization?tenant=other", headers=headers)).status_code, 400
                )

        asyncio.run(check())
        with self.pool.begin() as tx:
            self.assertRaises(PermissionError, developers.manage, tx, self.other, "dev_rotate")
            self.assertRaises(PermissionError, developers.manage, tx, self.owner, "dev_enroll")
            new = developers.manage(tx, self.owner, "dev_rotate")["secret"]
        self.assertRaises(HTTPException, self.directory.charge, self.key, "usage:read")
        self.assertEqual(self.directory.charge(new, "usage:read").used, 2)
        with self.pool.begin() as tx:
            org.mutate(tx, self.first, "pause_org", str(self.tenant))
        self.assertRaises(HTTPException, self.directory.charge, new, "usage:read")
        with self.pool.begin() as tx:
            org.mutate(tx, self.first, "resume_org", str(self.tenant))
        self.assertRaises(HTTPException, self.directory.charge, new, "usage:read")

    def test_production_review(self):
        with self.pool.begin() as tx:
            developers.manage(tx, self.owner, "dev_request")
            admin.change(tx, self.first, "dev_approve", str(self.tenant))
            pending = str(tx.scalar(select(s.proposals.c.id).where(s.proposals.c.target == self.tenant)))
            self.assertRaises(PermissionError, admin.change, tx, self.first, "accept_change", pending)
            self.assertRaises(PermissionError, admin.change, tx, self.owner, "accept_change", pending)
            admin.change(tx, self.peer, "accept_change", pending)
            self.assertEqual(developers.describe(tx, self.tenant)["review"], "approved")
            self.assertRaises(PermissionError, admin.change, tx, self.peer, "accept_change", pending)
        self.assertRaises(HTTPException, self.directory.charge, self.key, "production:read")
        self.assertEqual(self.directory.charge(self.key, "status:read").environment, "sandbox")

    def test_quota_and_revocation(self):
        with self.pool.begin() as tx:
            tx.execute(
                update(s.developers).where(s.developers.c.organization_id == self.tenant).values(used=99)
            )

        def consume(_):
            try:
                return self.directory.charge(self.key, "usage:read").used
            except HTTPException as error:
                return error.status_code

        with ThreadPoolExecutor(4) as pool:
            self.assertCountEqual(pool.map(consume, range(4)), [100, 429, 429, 429])
        with self.pool.begin() as tx:
            developers.manage(tx, self.owner, "dev_revoke")
        self.assertEqual(consume(0), 403)

    def test_pending_review_does_not_block_suspension(self):
        with self.pool.begin() as tx:
            developers.manage(tx, self.owner, "dev_request")
            admin.change(tx, self.first, "dev_approve", str(self.tenant))
            target = select(s.proposals.c.id).where(s.proposals.c.target == self.tenant)
            stale = str(tx.scalar(target))
            admin.change(tx, self.first, "pause_org", str(self.tenant))
            self.assertRaises(PermissionError, admin.change, tx, self.peer, "accept_change", stale)
            admin.change(tx, self.peer, "accept_change", str(tx.scalar(target)))
            self.assertEqual(developers.describe(tx, self.tenant)["review"], "none")
        self.assertRaises(HTTPException, self.directory.charge, self.key, "status:read")

    def test_owner_closure(self):
        from backend.app import privacy

        with self.pool.begin() as tx:
            privacy.erase(tx, self.owner)
            self.assertIsNone(developers.describe(tx, self.tenant))
            self.assertFalse(org.membership(tx, self.owner).active)
            self.assertEqual(
                tx.scalar(select(s.organizations.c.status).where(s.organizations.c.id == self.tenant)),
                "closed",
            )
        self.assertRaises(HTTPException, self.directory.charge, self.key, "organization:read")

    def test_expired_retention(self):
        from datetime import UTC, datetime, timedelta

        from backend.app.retention import purge

        old = datetime.now(UTC) - timedelta(days=2)
        dates = {"created_at": old, "expires_at": old + timedelta(minutes=15)}
        with self.pool.begin() as tx:
            tx.execute(
                update(s.developers).where(s.developers.c.organization_id == self.tenant).values(**dates)
            )
            expired = add(tx, "notifications", user_id=self.owner, template_code="device_added", **dates)
            current = add(
                tx,
                "notifications",
                user_id=self.owner,
                template_code="device_added",
                expires_at=old + timedelta(days=4),
            )
        self.assertRaises(HTTPException, self.directory.charge, self.key, "organization:read")
        with self.pool.begin() as tx:
            purge(tx)
            self.assertIsNone(
                tx.scalar(select(s.developers.c.digest).where(s.developers.c.organization_id == self.tenant))
            )
            ids = tx.scalars(
                select(s.metadata.tables["notifications"].c.id).where(
                    s.metadata.tables["notifications"].c.user_id == self.owner
                )
            ).all()
            self.assertNotIn(expired, ids)
            self.assertIn(current, ids)

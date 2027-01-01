import asyncio
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy import func, insert, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app import schema as s
from backend.app.database import engine, require_fresh_cluster, sessions
from backend.app.main import app
from backend.app.operations import Page, RetryConflict, request_ids, submit_probe, work_once


def add(db: Session, name: str, **values: object) -> UUID:
    table = s.metadata.tables[name]
    return db.execute(insert(table).values(**values).returning(table.c.id)).scalar_one()


class DatabaseTests(unittest.TestCase):
    def setUp(self) -> None:
        db = engine()
        self.addCleanup(db.dispose)
        self.pool = sessions(db)
        self.until = datetime.now(UTC) + timedelta(hours=1)
        with self.pool.begin() as tx:
            self.user = add(tx, "users", status="active")
            self.other = add(tx, "users", status="active")
            self.tenant = add(tx, "organizations", status="approved")
            self.foreign = add(tx, "organizations", status="approved")
            self.role = add(tx, "roles", organization_id=self.tenant, code="staff")
            self.actor = add(
                tx,
                "organization_members",
                organization_id=self.tenant,
                user_id=self.user,
                role_id=self.role,
                active=True,
            )
            provider = add(tx, "provider_integrations", code=str(uuid4()), environment="synthetic")
            self.credential = add(
                tx,
                "identity_credentials",
                user_id=self.user,
                provider_id=provider,
                kind="sample",
                status="verified",
                expires_at=self.until,
            )
            self.request = add(
                tx,
                "verification_requests",
                organization_id=self.tenant,
                user_id=self.user,
                member_id=self.actor,
                credential_id=self.credential,
                purpose="entry",
                claim="adult",
                expires_at=self.until,
            )

    def reject(self, name: str, **values: object) -> None:
        with self.assertRaises(IntegrityError), self.pool.begin() as tx:
            add(tx, name, **values)

    def test_ownership_and_lifetime(self) -> None:
        self.reject(
            "organization_members", organization_id=self.foreign, user_id=self.user, role_id=self.role
        )
        self.reject("consent_records", request_id=self.request, organization_id=self.foreign, approved=True)
        self.reject("provider_integrations", code="invalid", environment="live")
        with self.pool.begin() as tx:
            device = add(tx, "devices", user_id=self.user)
        self.reject("sessions", device_id=device, user_id=self.other, expires_at=self.until)
        self.reject(
            "sessions", device_id=device, user_id=self.user, expires_at=self.until - timedelta(days=1)
        )
        self.reject(
            "verification_requests",
            organization_id=self.tenant,
            user_id=self.other,
            member_id=self.actor,
            credential_id=self.credential,
            purpose="entry",
            claim="adult",
            expires_at=self.until,
        )

    def test_consent(self) -> None:
        link = {"organization_id": self.tenant, "request_id": self.request}
        self.reject("disclosure_grants", **link, approved=True)
        with self.pool.begin() as tx:
            add(tx, "consent_records", **link, approved=False)
        self.reject("disclosure_grants", **link, approved=False)
        self.reject("disclosure_grants", **link, approved=True)
        self.reject("consent_records", **link, approved=True)

    def test_unique_grant(self) -> None:
        link = {"organization_id": self.tenant, "request_id": self.request, "approved": True}
        with self.pool.begin() as tx:
            add(tx, "consent_records", **link)
            add(tx, "disclosure_grants", **link)
        self.reject("disclosure_grants", **link)

    def test_pagination(self) -> None:
        for values in [
            {"limit": 0},
            {"limit": 101},
            {"limit": True},
            {"offset": -1},
            {"offset": 10001},
            {"other": 3},
        ]:
            with self.assertRaises(ValidationError):
                Page.model_validate(values)
        with self.pool.begin() as tx:
            self.assertEqual(request_ids(tx, self.tenant, self.actor, Page(limit=1)), [self.request])
            self.assertEqual(request_ids(tx, self.tenant, self.actor, Page(limit=100, offset=1)), [])
            with self.assertRaises(PermissionError):
                request_ids(tx, self.foreign, self.actor, Page())
            tx.execute(
                update(s.organizations).where(s.organizations.c.id == self.tenant).values(status="suspended")
            )
            with self.assertRaises(PermissionError):
                submit_probe(tx, self.tenant, self.actor, uuid4(), uuid4())

    def test_retries_and_worker(self) -> None:
        key, sample = uuid4(), uuid4()

        def send(_: int) -> UUID:
            with self.pool.begin() as tx:
                return submit_probe(tx, self.tenant, self.actor, key, sample)

        def consume(_: int) -> bool:
            with self.pool.begin() as tx:
                return work_once(tx)

        with self.assertRaises(RuntimeError), self.pool.begin() as tx:
            submit_probe(tx, self.tenant, self.actor, key, sample)
            raise RuntimeError("simulate abort")
        with self.pool.begin() as tx:
            self.assertIsNone(tx.scalar(select(s.commands.c.id).where(s.commands.c.retry_key == key)))
        with ThreadPoolExecutor(6) as pool:
            self.assertEqual(len(set(pool.map(send, range(12)))), 1)
            with self.assertRaises(RetryConflict), self.pool.begin() as tx:
                submit_probe(tx, self.tenant, self.actor, key, uuid4())
            with self.assertRaises(RuntimeError), self.pool.begin() as tx:
                self.assertTrue(work_once(tx))
                raise RuntimeError("worker abort")
            self.assertEqual(sum(pool.map(consume, range(8))), 1)
        with self.pool.begin() as tx:
            events = s.metadata.tables["audit_events"]
            self.assertEqual(
                tx.scalar(
                    select(func.count()).select_from(events).where(events.c.organization_id == self.tenant)
                ),
                1,
            )

    def test_readiness(self) -> None:
        async def check() -> None:
            async with (
                app.router.lifespan_context(app),
                AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
            ):
                response = await client.get("/api/v1/ready")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json(), {"status": "ready"})

        asyncio.run(check())

    def test_preflight_refuses_existing_data(self) -> None:
        db = engine()
        self.addCleanup(db.dispose)
        with self.assertRaisesRegex(RuntimeError, "populated database"):
            require_fresh_cluster(db)

    def test_member_isolation(self) -> None:
        with self.pool.begin() as tx:
            other = add(
                tx,
                "organization_members",
                organization_id=self.tenant,
                user_id=self.other,
                role_id=self.role,
                active=True,
            )
            self.assertEqual(request_ids(tx, self.tenant, other, Page()), [])
            key, sample = uuid4(), uuid4()
            with tx.begin_nested() as savepoint:
                first = submit_probe(tx, self.tenant, self.actor, key, sample)
                second = submit_probe(tx, self.tenant, other, key, sample)
                self.assertNotEqual(first, second)
                savepoint.rollback()
            tx.execute(update(s.users).where(s.users.c.id == self.user).values(status="suspended"))
            with self.assertRaises(PermissionError):
                request_ids(tx, self.tenant, self.actor, Page())

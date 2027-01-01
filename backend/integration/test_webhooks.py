import asyncio
import sqlite3
import tempfile
from pathlib import Path
from time import time
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch
from uuid import uuid4

import httpx
from fastapi import Response

from backend.app import webhooks as w
from backend.app.developer_sandbox import SCOPES, Directory, application


class HookTests(IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test.db"
        self.key = w.SigningKey()
        self.app = w.receiver(self.key, self.path)
        self.channel = w.Channel(self.key, self.app)
        self.event = uuid4()

    def count(self):
        db = sqlite3.connect(self.path)
        try:
            return db.execute("SELECT count(*) FROM inbox").fetchone()[0]
        finally:
            db.close()

    async def test_signature(self):
        now = int(time())
        good = w.headers(self.key, self.event, now)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app)) as client:
            for invalid in (
                w.headers(self.key, self.event, now - 301),
                w.headers(self.key, self.event, now + 302),
                w.headers(w.SigningKey(self.key.secret), self.event, now),
                good | {"htp-event": str(uuid4())},
                good | {"htp-signature": "a" * 64},
            ):
                self.assertEqual((await client.post(w.URL, content=w.BODY, headers=invalid)).status_code, 403)
            self.assertEqual(
                (
                    await client.post(w.URL, content=w.BODY.replace(b"sandbox", b"invalid"), headers=good)
                ).status_code,
                403,
            )
            self.assertEqual(self.count(), 0)
            self.assertEqual((await client.post(w.URL, content=w.BODY, headers=good)).status_code, 204)
            self.assertEqual(self.count(), 1)

    async def test_retry_and_restart(self):
        attempts = []

        @self.app.middleware("http")
        async def lost(request, call_next):
            response = await call_next(request)
            attempts.append(request.headers["htp-event"])
            return Response(status_code=503) if len(attempts) == 1 else response

        self.assertTrue(await self.channel.deliver(self.event))
        self.assertEqual(attempts, [str(self.event)] * 2)
        restarted = w.Channel(self.key, w.receiver(self.key, self.path))
        self.assertTrue(all(await asyncio.gather(*(restarted.deliver(self.event) for _ in range(10)))))
        self.assertEqual(self.count(), 1)
        rotated = w.SigningKey(audience=self.key.audience)
        self.assertFalse(await w.Channel(rotated, self.app).deliver(uuid4()))
        new = w.Channel(rotated, w.receiver(rotated, self.path))
        self.assertTrue(await new.deliver(self.event))
        self.assertEqual(self.count(), 1)

    async def test_retry_limit(self):
        attempts = []

        @self.app.middleware("http")
        async def outage(request, call_next):
            attempts.append(True)
            return Response(status_code=503)

        self.assertFalse(await self.channel.deliver(self.event))
        self.assertEqual(len(attempts), 3)
        self.assertEqual(self.count(), 0)
        with patch.dict("os.environ", HTP_ENV="production"), self.assertRaises(RuntimeError):
            await self.channel.deliver(self.event)

    async def test_subscription_isolation(self):
        directory = Directory()
        owner = directory.register(SCOPES)
        other = directory.register(SCOPES)
        app = application(directory, hooks={directory._digest(owner): self.channel})
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="https://sandbox.invalid"
        ) as client:

            async def status(key):
                return (
                    await client.get("/v1/status", headers={"Authorization": "Bearer " + key})
                ).status_code

            self.assertEqual(await status(other), 200)
            self.assertEqual(self.count(), 0)
            self.assertEqual(await status(owner), 200)
            directory.revoke(owner)
            self.assertEqual(await status(owner), 403)
            self.assertEqual(self.count(), 1)

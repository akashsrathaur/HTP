import asyncio
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from httpx import ASGITransport, AsyncClient

from backend.app.developer_sandbox import SCOPES, Directory, application


class DeveloperTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.now = 0
        self.directory = Directory(lambda: self.now)
        self.app = application(self.directory)
        self.http = AsyncClient(transport=ASGITransport(app=self.app), base_url="https://sandbox.invalid")
        self.addAsyncCleanup(self.http.aclose)

    async def read(self, key, path="/v1/status"):
        return await self.http.get(path, headers={"Authorization": "Bearer " + key})

    async def test_scopes(self):
        self.assertRaises(ValueError, self.directory.register, frozenset({"admin"}))
        key = self.directory.register(frozenset({"status:read"}))
        with self.assertLogs("htp.http", level="INFO") as logs:
            self.assertEqual((await self.http.get("/v1/status")).status_code, 403)
            self.assertEqual((await self.read(key, "/v1/usage")).status_code, 403)
            self.assertEqual((await self.read(key, "https://other.invalid/v1/status")).status_code, 403)
            self.assertEqual(
                (
                    await self.http.get("/v1/status", headers=[("Authorization", "Bearer " + key)] * 2)
                ).status_code,
                403,
            )
            self.assertEqual((await self.read(key)).json(), {"environment": "sandbox", "version": "v1"})
            with patch.dict("os.environ", HTP_ENV="production"):
                self.assertEqual((await self.read(key)).status_code, 403)
                self.assertRaises(RuntimeError, application, self.directory)
        self.assertNotIn(key, str(logs.output))
        self.assertNotIn(key, str(self.app.openapi()))

    async def test_rotation_and_revocation(self):
        original = self.directory.register(SCOPES)
        self.assertEqual((await self.read(original)).status_code, 200)
        key = self.directory.rotate(original)
        self.assertEqual((await self.read(original)).status_code, 403)
        self.assertEqual((await self.read(key, "/v1/usage")).json()["used"], 2)
        self.directory.revoke(key)
        self.assertEqual((await self.read(key)).status_code, 403)
        self.assertRaises(PermissionError, self.directory.rotate, key)
        key = self.directory.register(SCOPES)
        self.now = 899
        key = self.directory.rotate(key)
        self.now = 900
        self.assertEqual((await self.read(key)).status_code, 403)

    async def test_quota(self):
        key = self.directory.register(SCOPES, 3)
        responses = await asyncio.gather(*(self.read(key) for _ in range(16)))
        self.assertCountEqual([r.status_code for r in responses], [200] * 3 + [429] * 13)
        self.assertEqual((await self.read(self.directory.rotate(key))).status_code, 429)
        self.assertEqual((await self.read(self.directory.register(SCOPES))).status_code, 200)

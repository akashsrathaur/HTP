import os
import unittest
from unittest.mock import patch

import httpx

from backend.app.identity import validate_origin
from backend.app.managed import factory


class IdentityBoundary(unittest.IsolatedAsyncioTestCase):
    def test_origin(self):
        self.assertEqual(validate_origin("https://localhost:8443"), "localhost")
        for origin in (
            "",
            "http://localhost",
            "https://local.test/",
            "https://a@local.test",
            "https://local.test?x=1",
            "https://*.test",
        ):
            with self.assertRaises(ValueError):
                validate_origin(origin)

    async def test_disabled_and_restricted(self):
        env = {
            "HTP_ENV": "private-staging",
            "HTP_DB_HOST": "localhost",
            "HTP_DB_PORT": "5432",
            "HTP_DB_NAME": "postgres",
            "HTP_CACHE_HOST": "localhost",
            "HTP_CACHE_PORT": "6379",
            "HTP_MOUNTS": "/missing",
        }
        origin = "https://private.invalid"
        route = "/api/v1/identity/begin"
        with patch.dict(os.environ, env, clear=True):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=factory()), base_url=origin
            ) as client:
                self.assertEqual((await client.post(route, json={})).status_code, 404)
            os.environ["HTP_IDENTITY_ORIGIN"] = origin
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=factory()), base_url=origin, headers={"Origin": origin}
            ) as client:
                for path in (route + "?owner=x", "/api/v1/identity/enroll"):
                    self.assertEqual((await client.post(path, json={})).status_code, 403)
                self.assertEqual((await client.post(route, content="{}")).status_code, 403)
                self.assertEqual((await client.post(route, json=[])).status_code, 403)
                self.assertEqual(
                    (await client.post(route, json={}, headers={"Host": "wrong.invalid"})).status_code, 403
                )
                with self.assertLogs("htp.identity", level="ERROR") as messages:
                    result = await client.post(route, json={"marker": "NEVER_ECHO"})
                self.assertEqual(result.status_code, 503)
                self.assertEqual(result.json(), {"error": "unavailable"})
                self.assertNotIn("NEVER_ECHO", str(messages.output))

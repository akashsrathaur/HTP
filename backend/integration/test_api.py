import asyncio
import unittest

from httpx import ASGITransport, AsyncClient

from backend.app.main import app


class ApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_health(self) -> None:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            result = await client.get("/api/v1/health")
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.json(), {"status": "ok", "mode": "preview"})
            self.assertEqual(result.headers["cache-control"], "no-store")
            self.assertEqual((await client.post("/api/v1/health")).status_code, 405)

    async def test_isolation(self) -> None:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            responses = await asyncio.gather(
                *(
                    client.get(
                        "/api/v1/health", headers={"Origin": "https://example.invalid", "X-Probe": str(i)}
                    )
                    for i in range(16)
                )
            )
            for result in responses:
                self.assertEqual(result.json(), {"status": "ok", "mode": "preview"})
                self.assertNotIn("access-control-allow-origin", result.headers)
            for path in ("/docs", "/openapi.json", "/api/v1/users", "/.env"):
                self.assertEqual((await client.get(path)).status_code, 404)

    def test_no_other_routes(self) -> None:
        self.assertEqual(
            [getattr(route, "path", None) for route in app.routes], ["/api/v1/health", "/api/v1/ready"]
        )

    async def test_readiness_and_redaction(self) -> None:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            with self.assertLogs("htp.http", level="INFO") as logs:
                responses = await asyncio.gather(
                    client.get("/api/v1/ready"),
                    client.get("/api/v1/health?probe=NEVER_ECHO"),
                    client.get("/NEVER_ECHO", headers={"X-Correlation-ID": "NEVER_ECHO"}),
                    client.request("GET", "/api/v1/health", content=b"NEVER_ECHO"),
                )
            self.assertEqual([r.status_code for r in responses], [503, 400, 404, 400])
            self.assertEqual(len({r.headers["x-correlation-id"] for r in responses}), 4)
            self.assertNotIn("NEVER_ECHO", str(logs.output))
            for r in responses:
                self.assertEqual(set(r.json()), {"error", "correlation_id"})
                self.assertNotIn("NEVER_ECHO", r.text)
                self.assertEqual(r.json()["correlation_id"], r.headers["x-correlation-id"])

    async def test_dependency_failure_does_not_leak(self) -> None:
        from backend.app.main import dependencies_ready

        def unavailable() -> bool:
            raise TimeoutError("NEVER_ECHO")

        app.dependency_overrides[dependencies_ready] = unavailable
        self.addCleanup(app.dependency_overrides.pop, dependencies_ready)
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            with self.assertLogs("htp.http", level="ERROR") as logs:
                response = await client.get("/api/v1/ready")
            self.assertEqual(response.status_code, 500)
            self.assertEqual(response.json()["error"], "internal_error")
            self.assertNotIn("NEVER_ECHO", response.text + str(logs.output))

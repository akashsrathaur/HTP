"""Run only inside scripts/services.sh. Exercise real transport and redis outage."""

import socket
import threading
import time
import unittest

import httpx
import uvicorn

from backend.app.database import socket_root
from backend.app.main import app


class LiveReadiness(unittest.TestCase):
    def test_outage_and_recovery(self) -> None:
        root = socket_root()
        active = root / "redis.sock"
        paused = root / "redis-test-paused.sock"
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
            with httpx.Client(
                base_url=f"http://127.0.0.1:{port}/api/v1/", trust_env=False, timeout=10
            ) as client:
                for expected in (200, 503, 200):
                    if expected == 503:
                        active.rename(paused)
                    server = uvicorn.Server(uvicorn.Config(app, access_log=False, log_config=None))
                    # Use a new listener and Redis connection pool for each availability state.
                    thread = threading.Thread(
                        target=server.run, kwargs={"sockets": [listener.dup()]}, daemon=True
                    )
                    thread.start()
                    try:
                        for _ in range(100):
                            if server.started:
                                break
                            time.sleep(0.05)
                        self.assertTrue(server.started)
                        self.assertEqual(
                            client.get("health", headers={"Connection": "close"}).status_code, 200
                        )
                        result = client.get("ready", headers={"Connection": "close"})
                        self.assertEqual(result.status_code, expected)
                        self.assertNotIn(str(root), result.text)
                        if expected == 503:
                            self.assertEqual(result.json()["error"], "unavailable")
                    finally:
                        server.should_exit = True
                        thread.join(timeout=10)
                        if expected == 503:
                            paused.rename(active)
                    self.assertFalse(thread.is_alive())

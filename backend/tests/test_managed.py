import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from backend.app.managed import Settings, factory


class IsolationTests(unittest.TestCase):
    def test_process_boundary(self):
        for env in (
            {"HTP_ENV": "production"},
            {"HTP_ENV": "private-staging", "HTP_SERVICE_DIR": "x"},
            {"HTP_ENV": "private-staging", "HTP_SYNTHETIC_AUTH": "enabled"},
        ):
            with patch.dict(os.environ, env, clear=True), self.assertRaises(RuntimeError):
                factory()

    def test_mounts(self):
        with TemporaryDirectory() as folder:
            settings = Settings("localhost", 5432, "postgres", "localhost", 6379, Path(folder))
            file = Path(folder) / "redis"
            file.write_text("fixture")
            file.chmod(0o644)
            with self.assertRaises(ValueError):
                settings.secret("redis")
            file.chmod(0o600)
            self.assertEqual(settings.secret("redis"), "fixture")
            file.write_text("")
            with self.assertRaises(ValueError):
                settings.secret("redis")

import os
import unittest
from unittest.mock import patch

from backend.app.config import validate_environment


class ConfigurationTests(unittest.TestCase):
    def test_preview_only(self) -> None:
        with patch.dict(os.environ, {"HTP_ENV": "preview"}):
            validate_environment()
        for value in ("", "preview ", "production", "staging", "PREVIEW"):
            with (
                self.subTest(value=value),
                patch.dict(os.environ, {"HTP_ENV": value}),
                self.assertRaises(RuntimeError),
            ):
                validate_environment()

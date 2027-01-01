import hashlib
import io
import unittest
import zipfile
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts.sign_release import NAMES, package, recheck, sign, verify


class SignatureTests(unittest.TestCase):
    def test_integrity(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            key = Ed25519PrivateKey.generate()
            pin = key.public_key()
            inputs = {name: name.encode() for name in NAMES}
            sign(root, "a", inputs, key)
            self.assertEqual(verify(root, "a", pin), inputs)
            fingerprint = hashlib.sha256(pin.public_bytes_raw()).hexdigest()
            self.assertEqual(recheck(root, "a", fingerprint), inputs)
            with self.assertRaises(ValueError):
                recheck(root, "a", "0" * 64)
            with self.assertRaises(InvalidSignature):
                verify(root, "a", Ed25519PrivateKey.generate().public_key())
            with self.assertRaises(ValueError):
                verify(root, "b", pin)
            for name, data in inputs.items():
                file = root / f"{name}.zip"
                file.write_bytes(data + b"changed")
                with self.assertRaises(ValueError):
                    verify(root, "a", pin)
                file.unlink()
                with self.assertRaises(FileNotFoundError):
                    verify(root, "a", pin)
                file.write_bytes(data)
            (root / "manifest.json").write_bytes(b"{}")
            with self.assertRaises(InvalidSignature):
                verify(root, "a", pin)

    def test_runtime_secrets_excluded(self):
        with TemporaryDirectory() as folder, chdir(folder):
            root = Path("apps/web/.next")
            for file in (
                "server/app/page.js",
                "static/client.js",
                "BUILD_ID",
                "routes-manifest.json",
                "app-path-routes-manifest.json",
                "build-manifest.json",
                "images-manifest.json",
            ):
                (root / file).parent.mkdir(parents=True, exist_ok=True)
                (root / file).write_text("public")
            for file in (
                "server/preview-props.json",
                "server/server-reference-manifest.json",
                "server/server-reference-manifest.js",
                "prerender-manifest.json",
            ):
                (root / file).write_text("sensitive fixture")
            with zipfile.ZipFile(io.BytesIO(package("web"))) as archive:
                self.assertIn("server/app/page.js", archive.namelist())
                for item in archive.namelist():
                    self.assertEqual(archive.read(item), b"public")

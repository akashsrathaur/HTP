import subprocess
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.release_plan import plan


class ReleasePlan(unittest.TestCase):
    def git(self, *args):
        return (
            subprocess.check_output(
                [
                    "git",
                    "-c",
                    "user.name=Fixture",
                    "-c",
                    "user.email=fixture@example.invalid",
                    "-c",
                    "commit.gpgsign=false",
                    "-c",
                    "core.hooksPath=/dev/null",
                    *args,
                ],
                cwd=self.root,
            )
            .decode()
            .strip()
        )

    def commit(self):
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")
        return self.git("rev-parse", "HEAD")

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.git("init", "-q", "--object-format=sha1")
        (self.root / "pyproject.toml").write_text('[project]\nversion="0.0.1"')
        (self.root / "uv.lock").write_text("one")
        (self.root / "pnpm-lock.yaml").write_text("two")
        self.old = self.commit()
        (self.root / "uv.lock").write_text("three")
        self.head = self.commit()

    def test_repeatable(self):
        with ThreadPoolExecutor(2) as pool:
            a, b = pool.map(lambda _: plan(self.root, "local", self.old), range(2))
        self.assertEqual(a, b)
        self.assertIs(a["deploy"], False)
        self.assertEqual(a["mode"], "preview")
        self.assertIn(self.old, str(a["rollback"]))
        self.assertIn(self.head, str(a["candidate"]))

    def test_denials(self):
        for env, ref in [
            ("production", self.old),
            ("staging", self.old),
            ("development", self.old),
            ("local", "HEAD"),
            ("local", self.head),
            ("local", ""),
        ]:
            with self.assertRaises(ValueError):
                plan(self.root, env, ref)
        self.git("checkout", "-q", "--detach", self.old)
        with self.assertRaises(subprocess.CalledProcessError):
            plan(self.root, "local", self.head)

    def test_inputs(self):
        (self.root / "extra").write_text("unknown")
        with self.assertRaises(ValueError):
            plan(self.root, "local", self.old)
        (self.root / "uv.lock").unlink()
        self.commit()
        with self.assertRaises(subprocess.CalledProcessError):
            plan(self.root, "local", self.old)

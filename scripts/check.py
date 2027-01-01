"""Offline checks for the dependency-free bootstrap."""

import ast
import hashlib
import re
import subprocess
import sys
from pathlib import Path

files = subprocess.check_output(["git", "ls-files", "-co", "--exclude-standard", "-z"])
errors = []
for filename in files.decode().split("\0"):
    path = Path(filename)
    if not path.is_file():
        continue
    if path.is_symlink() or (path.name.startswith(".env") and path.name != ".env.example"):
        errors.append(f"Unexpected file {path}")
        continue
    if path == Path("apps/mobile/htp.png"):
        if (
            hashlib.sha256(path.read_bytes()).hexdigest()
            != "1f7b78565c85e4af6d57f3c8b7bcf55eac87d4291c0d77a515ff6af5165f6aa8"
        ):
            errors.append("Review the updated HTP launcher artwork")
        continue
    data = path.read_text()
    if not data.endswith("\n") or any(line.rstrip() != line for line in data.splitlines()):
        errors.append(f"Whitespace {path}")
    if re.search(r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----|AKIA[A-Z0-9]{16}|ghp_\w{36}", data):
        errors.append(f"Possible secret in {path}")
    if path.suffix == ".py":
        tree = ast.parse(data, filename)
        if any(isinstance(node, ast.ExceptHandler) and node.type is None for node in ast.walk(tree)):
            errors.append(f"Bare except in {path}")
if errors:
    raise SystemExit("\n".join(errors))
for command in [
    [sys.executable, "-m", "unittest", "discover", "-s", "backend/tests", "-v"],
    ["node", "scripts/typecheck.cjs"],
    ["node", "--test", "scripts/health.test.mjs", "scripts/journey.test.mjs", "scripts/sources.test.cjs"],
    ["git", "diff", "--check"],
]:
    subprocess.run(command, check=True)

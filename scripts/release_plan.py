"""Describe committed preview inputs without building or deploying anything."""

import argparse
import hashlib
import json
import re
import subprocess
import tomllib
from pathlib import Path


def plan(root: Path, environment: str, rollback: str) -> dict[str, object]:
    if environment != "local" or not re.fullmatch("[0-9a-f]{40}", rollback):
        raise ValueError("Expected local target and full rollback commit")

    def git(*args: str) -> bytes:
        return subprocess.run(
            ["git", "--no-replace-objects", *args], cwd=root, check=True, capture_output=True
        ).stdout

    def source() -> str:
        if git("rev-parse", "--show-prefix").strip() or git("status", "--porcelain", "--untracked-files=all"):
            raise ValueError("Use a clean repository root")
        return git("rev-parse", "HEAD").decode().strip()

    head = source()
    if rollback == head or git("cat-file", "-t", rollback).strip() != b"commit":
        raise ValueError("Expected an earlier commit")
    git("merge-base", "--is-ancestor", rollback, head)

    def revision(commit: str) -> dict[str, object]:
        def read(name: str) -> bytes:
            blob = git("cat-file", "blob", f"{commit}:{name}")
            if not blob.strip():
                raise ValueError("Empty release input")
            return blob

        version = tomllib.loads(read("pyproject.toml").decode())["project"]["version"]
        if not isinstance(version, str) or not re.fullmatch(
            r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}", version
        ):
            raise ValueError("Invalid project version")
        return {
            "commit": commit,
            "version": version,
            "lock_sha256": {
                name: hashlib.sha256(read(name)).hexdigest() for name in ("uv.lock", "pnpm-lock.yaml")
            },
        }

    result = {
        "environment": environment,
        "mode": "preview",
        "deploy": False,
        "candidate": revision(head),
        "rollback": revision(rollback),
    }
    if source() != head:
        raise ValueError("Source changed during planning")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--environment", required=True, choices=["local"])
    parser.add_argument("--rollback", required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(plan(Path.cwd(), args.environment, args.rollback), sort_keys=True))
    except (ValueError, KeyError, subprocess.CalledProcessError):
        parser.error("Check clean source, committed inputs and rollback ancestry")

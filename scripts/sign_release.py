"""Sign local rehearsal artifacts only. Never grant promotion authority."""

import argparse
import hashlib
import io
import json
import subprocess
import tempfile
import zipfile
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from scripts.rollout import bundle

NAMES = ("api", "web", "admin", "verifier", "android")


def manifest(revision: str, artifacts: dict[str, bytes]) -> bytes:
    if set(artifacts) != set(NAMES) or not all(artifacts.values()):
        raise ValueError("Incomplete release")
    return json.dumps(
        {
            "scope": "local-rehearsal-only",
            "commit": revision,
            "files": [
                {"filename": name + ".zip", "sha256": hashlib.sha256(artifacts[name]).hexdigest()}
                for name in NAMES
            ],
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


def verify(folder: Path, revision: str, trusted: Ed25519PublicKey) -> dict[str, bytes]:
    document = (folder / "manifest.json").read_bytes()
    trusted.verify((folder / "manifest.sig").read_bytes(), document)
    artifacts = {name: (folder / f"{name}.zip").read_bytes() for name in NAMES}
    if document != manifest(revision, artifacts):
        raise ValueError("Release contents or revision mismatch")
    return artifacts


def sign(folder: Path, revision: str, artifacts: dict[str, bytes], key: Ed25519PrivateKey):
    document = manifest(revision, artifacts)
    for name, data in artifacts.items():
        (folder / f"{name}.zip").write_bytes(data)
    (folder / "manifest.json").write_bytes(document)
    (folder / "manifest.sig").write_bytes(key.sign(document))
    (folder / "test-key.pub").write_bytes(key.public_key().public_bytes_raw())


def package(name: str) -> bytes:
    android = name == "android"
    root = Path("apps/mobile/dist/android") if android else Path("apps") / name / ".next"
    required = (
        ["_expo", "metadata.json"]
        if android
        else [
            "server",
            "static",
            "BUILD_ID",
            "routes-manifest.json",
            "app-path-routes-manifest.json",
            "build-manifest.json",
            "images-manifest.json",
        ]
    )
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for entry in required:
            path = root / entry
            files = sorted(p for p in path.rglob("*") if p.is_file()) if path.is_dir() else [path]
            if not files:
                raise ValueError("Missing build output")
            for file in files:
                if file.relative_to(root).as_posix() in {
                    "server/preview-props.json",
                    "server/server-reference-manifest.json",
                    "server/server-reference-manifest.js",
                }:
                    continue
                if (
                    not file.resolve().is_relative_to(root.resolve())
                    or file.is_symlink()
                    or file.name.startswith(".env")
                ):
                    raise ValueError("Unexpected build input")
                archive.writestr(
                    zipfile.ZipInfo(file.relative_to(root).as_posix()),
                    file.read_bytes(),
                    compress_type=zipfile.ZIP_DEFLATED,
                )
    return data.getvalue()


def scan(revision: str, artifacts: dict[str, bytes]) -> None:
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "manifest.json").write_bytes(manifest(revision, artifacts))
        for name, data in artifacts.items():
            (root / f"{name}.zip").write_bytes(data)
        subprocess.run(
            ["gitleaks", "dir", "--redact", "--max-archive-depth=1", "--no-banner", directory], check=True
        )


def build():
    if subprocess.check_output(["git", "status", "--porcelain"]):
        raise RuntimeError("Clean checkout required")
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    artifacts = {"api": bundle(revision), **{name: package(name) for name in NAMES[1:]}}
    scan(revision, artifacts)
    Path("build").mkdir(exist_ok=True)
    folder = Path(tempfile.mkdtemp(dir="build", prefix="signed-"))
    key = Ed25519PrivateKey.generate()
    trusted = key.public_key()
    sign(folder, revision, artifacts, key)
    del key
    checked = verify(folder, revision, trusted)
    print(
        "Verified local test signatures",
        folder,
        "pinned key SHA256",
        hashlib.sha256(trusted.public_bytes_raw()).hexdigest(),
    )
    return checked


def recheck(folder: Path, revision: str, fingerprint: str):
    public = (folder / "test-key.pub").read_bytes()
    if hashlib.sha256(public).hexdigest() != fingerprint:
        raise ValueError("Signer fingerprint mismatch")
    return verify(folder, revision, Ed25519PublicKey.from_public_bytes(public))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--fingerprint", required=True)
    args = parser.parse_args()
    recheck(args.folder, args.revision, args.fingerprint)
    print("All local rehearsal artifacts verified")

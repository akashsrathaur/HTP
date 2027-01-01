"""Cross-client synthetic wallet exercise using the disposable browser account."""

import re
import subprocess
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
from sqlalchemy import update

from backend.app.database import engine
from backend.app.schema import credentials, issuer_fixtures
from scripts.android_journey import adb, find, serial


def tap(name):
    x, y = find(name)
    adb("shell", "input", "tap", str(x), str(y))
    print("Android", name, flush=True)


def transfer(page, click, action, submit):
    tap("Mobile code")
    click(action)
    click("Confirm with passkey")
    value = page.locator("code").inner_text()
    if not re.fullmatch("[0-9]{12}", value):
        raise RuntimeError("Invalid code")
    click("Done")
    subprocess.run(
        ["adb", "-s", serial, "shell"],
        input=f"input text {value}\nexit\n".encode(),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=10,
        check=True,
    )
    time.sleep(0.4)
    adb("shell", "input", "keyevent", "KEYCODE_ESCAPE")
    tap(submit)
    return value


def exercise(page, click):
    tap("Manage demo credentials")
    value = transfer(page, click, "Link Android wallet", "Connect")
    find("Passport · Revoked")
    with httpx.Client(trust_env=False) as client:
        if (
            client.post(
                "http://127.0.0.1:8124/api/v1/mobile", json={"action": "pair", "key": value}
            ).status_code
            != 403
        ):
            raise RuntimeError("Pair replay")
    adb("reverse", "--remove", "tcp:8124")
    try:
        time.sleep(6)  # Let the existing HTTP keep-alive connection expire.
        tap("Refresh")
        find("Retry refresh")
        tree = adb("exec-out", "uiautomator", "dump", "/dev/tty")
        if b"Passport" in tree or b"PAN" in tree:
            raise RuntimeError("Credential visible offline")
        Path("build/android/offline.png").write_bytes(adb("exec-out", "screencap", "-p"))
    finally:
        adb("reverse", "--no-rebind", "tcp:8124", "tcp:8124")
    tap("Retry refresh")
    find("Passport · Revoked")
    tap("PAN · Not added")
    tap("Add demo credential")
    find("Unverified")
    tap("Start verification")
    find("Pending")
    with engine().begin() as db:
        db.execute(update(issuer_fixtures).where(issuer_fixtures.c.kind == "pan").values(approved=False))
    tap("Check result")
    find("Failed")
    with engine().begin() as db:
        db.execute(update(issuer_fixtures).where(issuer_fixtures.c.kind == "pan").values(approved=True))
    tap("Start verification")
    tap("Check result")
    find("Verified")
    Path("build/android/detail.png").write_bytes(adb("exec-out", "screencap", "-p"))
    now = datetime.now(UTC)
    with engine().begin() as db:
        db.execute(
            update(credentials)
            .where(credentials.c.kind == "pan")
            .values(created_at=now - timedelta(days=31), expires_at=now)
        )
    tap("Refresh")
    find("Expired")
    tap("Renew")
    tap("Check result")
    find("Verified")
    page.reload()
    page.get_by_text("PAN · Verified", exact=True).click()
    tap("Revoke credential")
    transfer(page, click, "Authorize mobile revocation · PAN", "Confirm revocation")
    find("Revoked")
    tap("All credentials")
    find("PAN · Revoked")
    Path("build/android/dashboard.png").write_bytes(adb("exec-out", "screencap", "-p"))
    page.reload()
    page.get_by_text("PAN · Revoked", exact=True).wait_for()


def check_logout():
    tap("Refresh")
    find("Wallet locked. Check the local service and link again.")
    tap("Cancel")
    print("Android wallet passed")

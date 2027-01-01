"""Native checks on the dedicated emulator with synthetic profiles only."""

import os
import re
import time
from pathlib import Path
from xml.etree import ElementTree

from playwright.sync_api import sync_playwright

from scripts.android_wallet import adb, find, tap, transfer
from scripts.qr_test import account, click
from scripts.verifier import provision


def snapshot(name):
    Path(f"build/android/{name}.png").write_bytes(adb("exec-out", "screencap", "-p"))


def permission(accept):
    accepted = (
        "permission_allow_foreground_only_button",
        "permission_allow_button",
        "permission_allow_one_time_button",
    )
    for _ in range(3):
        time.sleep(0.7)
        xml = adb("exec-out", "uiautomator", "dump", "/dev/tty")
        tree = ElementTree.fromstring(xml.split(b"</hierarchy>")[0] + b"</hierarchy>")
        for node in tree.iter("node"):
            if node.get("package") != "com.android.permissioncontroller":
                continue
            resource = node.get("resource-id", "").split("/")[-1]
            if resource in (accepted if accept else ("permission_deny_button",)):
                l, t, r, b = map(int, re.findall(r"\d+", node.attrib["bounds"]))
                adb("shell", "input", "tap", str((l + r) // 2), str((t + b) // 2))
                return
        if b"Local alerts enabled" in xml or b"Close scanner" in xml:
            break


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel=os.getenv("HTP_BROWSER"))
    page = account(browser)
    provision(1)
    page.reload()
    tap("Manage demo credentials")
    if os.getenv("HTP_CAMERA_CHART") != "1":
        transfer(page, lambda label: click(page, label), "Link Android wallet", "Connect")
        tap("Security and privacy")
        tap("Check secure storage")
        find("Secure storage verified. Test item removed.")
        snapshot("storage")
        tap("Enable and test local alerts")
        permission(True)
        find("Local alerts enabled. Test sent.")
        if os.getenv("HTP_NATIVE_APK") == "1" and b"dev.htp.wallet" not in adb(
            "shell", "cmd", "notification", "list"
        ):
            raise RuntimeError("No notification delivered")
        tap("Disable alerts")
        find("Alerts disabled")
        tap("Back to credentials")
        tap("Disconnect")
        tap("Manage demo credentials")
    transfer(page, lambda label: click(page, label), "Link mobile scanner", "Connect")
    find("Staff scanner")
    snapshot("staff")
    tap("Check admission at the door · Credential validity")
    permit = os.getenv("HTP_CAMERA_DENY") != "1"
    permission(permit)
    time.sleep(1)
    if not permit:
        find("Allow camera access in Settings to scan.")
    elif os.getenv("HTP_CAMERA_CHART") == "1":
        find("Invalid code. Close and try again.")
        print("Native camera decoded and rejected non-credential chart")
    else:
        find("Camera ready")

    find("Close scanner")
    tap("Close scanner")
    find("Manage demo credentials")
    browser.close()
    print("Android scanner journey passed")

"""Interact only with the dedicated HTP emulator after the startup check."""

import os
import re
import subprocess
import sys
import time
from pathlib import Path
from xml.etree import ElementTree

serial = sys.argv[1]
if not re.fullmatch(r"emulator-\d+", serial):
    raise SystemExit("Expected an emulator")


def adb(*args: str) -> bytes:
    return subprocess.check_output(["adb", "-s", serial, *args], timeout=20)


if adb("emu", "avd", "name").splitlines()[0] != b"HTP_API_35":
    raise SystemExit("Unexpected virtual device")


def find(label: str) -> tuple[int, int]:
    for _ in range(3):
        time.sleep(0.5)
        xml = adb("exec-out", "uiautomator", "dump", "/dev/tty")
        if b"</hierarchy>" not in xml:
            continue
        root = ElementTree.fromstring(xml.split(b"</hierarchy>")[0] + b"</hierarchy>")
        for node in root.iter("node"):
            if node.get("package") == (
                "dev.htp.wallet" if os.getenv("HTP_NATIVE_APK") == "1" else "host.exp.exponent"
            ) and label in (
                node.get("text"),
                node.get("content-desc"),
            ):
                left, top, right, bottom = map(int, re.findall(r"\d+", node.attrib["bounds"]))
                return (left + right) // 2, (top + bottom) // 2
    raise RuntimeError(f"Missing control: {label}")


if __name__ == "__main__":
    for step in (
        "Review a request",
        "Decline",
        "Return home",
        "Review a request",
        "Simulate approval",
        "View activity",
    ):
        x, y = find(step)
        if step == "Decline":
            Path("build/android/consent.png").write_bytes(adb("exec-out", "screencap", "-p"))
        adb("shell", "input", "tap", str(x), str(y))
        if step == "Simulate approval":
            time.sleep(1.6)
            adb("emu", "finger", "touch", "2")
            time.sleep(0.5)
            adb("emu", "finger", "remove")
            time.sleep(0.5)
            adb("shell", "input", "keyevent", "KEYCODE_BACK")
            find("No approval. Try again with an enrolled strong biometric or decline.")
            x, y = find(step)
            adb("shell", "input", "tap", str(x), str(y))
            time.sleep(1.6)
            adb("emu", "finger", "touch", "1")
            time.sleep(0.5)
            adb("emu", "finger", "remove")
        print(step, flush=True)
    find("Review example")

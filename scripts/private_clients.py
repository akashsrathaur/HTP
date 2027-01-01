"""Cross-client rehearsal. Never log or persist authentication material."""

import hashlib
import os
import re
import secrets
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from xml.etree import ElementTree

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app import disposable
from backend.app import schema as s


def check(ok, label):
    if not ok:
        raise RuntimeError("Private client check failed: " + label)


def approval(db, device):
    with Session(db) as tx, tx.begin():
        owner = tx.scalar(select(s.devices.c.user_id).where(s.devices.c.id == device))
        card = tx.scalar(select(s.credentials.c.id).where(s.credentials.c.user_id == owner))
        org, actor = tx.execute(select(s.members.c.organization_id, s.members.c.id)).one()
        ticket = disposable.issue(tx, owner, card)
        request = disposable.scan(tx, org, actor, ticket.reference)
        disposable.decide(tx, owner, ticket.id, request, True)


def adb(*args, input_data=None):
    return subprocess.run(
        ["adb", "-s", "emulator-5574", *args],
        input=input_data,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=True,
        timeout=20,
    ).stdout


def android(label, tap=True):
    for attempt in range(5):
        if attempt >= 1 and label in ("Refresh", "Disconnect"):
            adb("shell", "input", "swipe", "500", "1550", "500", "450", "360")
        time.sleep(0.35)
        xml = adb("exec-out", "uiautomator", "dump", "/dev/tty")
        if b"</hierarchy>" not in xml:
            continue
        for node in ElementTree.fromstring(xml.split(b"</hierarchy>")[0] + b"</hierarchy>").iter("node"):
            if node.get("package") == "dev.htp.wallet" and label in (
                node.get("text"),
                node.get("content-desc"),
            ):
                if tap:
                    a, b, c, d = map(int, re.findall(r"\d+", node.attrib["bounds"]))
                    adb("shell", "input", "tap", str((a + c) // 2), str((b + d) // 2))
                return
    raise RuntimeError("Android missing " + label)


def journeys(page, origin, db, client, device, store, outsider):
    page.set_default_timeout(12000)
    page.goto(origin + "/private")

    def click(label):
        page.get_by_role("button", name=label, exact=True).first.click()

    def code():
        click("Link Android")
        value = page.locator("code").inner_text()
        check(re.fullmatch("[0-9]{12}", value), "code format")
        check(page.locator("svg title").filter(has_text="One-time Android link").count() == 1, "link QR")
        click("Hide code")
        return value

    def pair(value, expected):
        result = client.post("pair", json={"code": value})
        check(result.status_code == expected, "pair status")
        return result.json()

    def mobile(token, action, expected):
        result = client.post(action, json={}, headers={"Authorization": "Bearer " + token})
        check(result.status_code == expected, "mobile " + action)
        return result.json()

    approval(db, device)
    page.set_viewport_size({"width": 375, "height": 820})
    click("हिन्दी")
    page.get_by_text("निजी वॉलेट", exact=True).wait_for()
    click("English")
    click("Sign in with passkey")
    page.get_by_text("Passport", exact=True).wait_for()
    page.add_script_tag(path="node_modules/axe-core/axe.min.js")
    violations = page.evaluate(
        """async()=> (await axe.run({runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}})).violations.map(v=>v.id)"""
    )
    check(not violations, "accessibility " + str(violations))
    page.screenshot(path="build/private-375.png", full_page=True)
    check(page.evaluate("document.documentElement.scrollWidth<=innerWidth"), "narrow layout")
    click("Withdraw approval")
    click("Cancel")
    click("Withdraw approval")
    click("Confirm withdrawal")
    page.get_by_role("button", name="Withdraw approval").wait_for(state="detached")
    page.set_viewport_size({"width": 1280, "height": 920})
    page.screenshot(path="build/private-1280.png", full_page=True)
    page.route("**/identity/wallet", lambda route: route.abort(), times=1)
    click("Refresh")
    page.locator("article [role=alert]").wait_for()
    check(page.get_by_text("Passport", exact=True).count() == 0, "offline browser data hidden")
    click("Refresh")
    page.get_by_text("Passport", exact=True).wait_for()
    value = code()
    token = pair(value, 200)["access"]
    pair(value, 403)
    check(mobile(token, "wallet", 200)["credentials"][0]["kind"] == "passport", "wallet")

    def request_code(auth, action, data):
        return client.post(action, json=data, headers={"Authorization": "Bearer " + auth})

    staff = secrets.token_urlsafe(32)
    store.set(
        "htp:flow:mobile:" + hashlib.sha256(staff.encode()).hexdigest(),
        hashlib.sha256(outsider.encode()).digest(),
        ex=60,
        nx=True,
    )

    def generate():
        result = request_code(token, "generate", {"kind": "passport"})
        check(result.status_code == 200, "generate " + str(result.status_code))
        ticket = result.json()
        check(re.fullmatch("[0-9]{12}", ticket["code"]), "manual code")
        return ticket

    ticket = generate()
    payload = {"code": ticket["code"]}
    check(request_code(token, "scan", payload).status_code == 403, "self denied")
    check(request_code(staff, "cancel-code", {"id": ticket["id"]}).status_code == 403, "wrong owner")
    check(request_code(token, "cancel-code", {"id": ticket["id"]}).status_code == 200, "cancel code")
    check(request_code(staff, "scan", payload).status_code == 403, "cancelled")
    expired_ticket = generate()
    store.getdel("htp:flow:verify:" + hashlib.sha256(expired_ticket["code"].encode()).hexdigest())
    check(request_code(staff, "scan", {"code": expired_ticket["code"]}).status_code == 403, "expired alias")
    ticket = generate()
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = sorted(
            pool.map(lambda _: request_code(staff, "scan", {"code": ticket["code"]}).status_code, range(2))
        )
    check(statuses == [200, 403], "one scan " + str(statuses))
    pending = request_code(token, "code-status", {"id": ticket["id"]}).json()
    check(pending["state"] == "pending" and pending["name"] == "Cedar Hall", "pending only")
    decision = {"id": ticket["id"], "request": pending["request"]}
    check(request_code(staff, "deny", decision).status_code == 403, "staff cannot decide")
    check(
        request_code(token, "allow", {**decision, "proof": "invalid"}).status_code == 403,
        "missing approval proof",
    )
    watch = {"id": pending["request"]}
    check(request_code(token, "result", watch).status_code == 403, "staff result isolated")
    check(request_code(staff, "result", watch).json() == {"state": "pending"}, "live pending")
    check(request_code(token, "cancel-code", {"id": ticket["id"]}).status_code == 200, "cancel pending")
    mobile(token, "logout-all", 403)
    mobile(token, "disconnect", 200)
    mobile(token, "wallet", 403)
    expired = code()
    key = "htp:flow:pair:" + hashlib.sha256(expired.encode()).hexdigest()
    check(store.set(key, store.get(key), xx=True, px=50), "shorten test code lifetime")
    time.sleep(0.12)
    pair(expired, 403)
    parent = pair(code(), 200)["access"]
    if os.getenv("HTP_CLIENT_TLS"):
        check(adb("emu", "avd", "name").splitlines()[0] == b"HTP_API_35", "dedicated device")
        approval(db, device)
        click("Refresh")
        page.get_by_role("button", name="Withdraw approval").wait_for()
        android("Private wallet")
        android("Link code")
        value = code()
        adb("shell", input_data=f"input text {value}\nexit\n".encode())
        adb("shell", "input", "keyevent", "KEYCODE_ESCAPE")
        android("Connect privately")
        android("Passport · Verified", False)
        pair(value, 403)
        android("Generate QR")
        android("Cancel code")
        android("Scan QR or enter code")
        android("Verification code", False)
        android("Back to wallet")
        Path("build/private-android.png").write_bytes(adb("exec-out", "screencap", "-p"))
        adb("reverse", "--remove", "tcp:8443")
        try:
            time.sleep(6)
            android("Refresh")
            android("Unable to refresh. Account hidden.", False)
            check(
                b"Passport" not in adb("exec-out", "uiautomator", "dump", "/dev/tty"),
                "offline Android data hidden",
            )
        finally:
            adb("reverse", "--no-rebind", "tcp:8443", "tcp:8443")
        android("Retry refresh")
        android("Passport · Verified", False)
        android("Withdraw approval")
        android("Confirm withdrawal")
        for _ in range(12):
            if all(item["state"] == "revoked" for item in mobile(parent, "history", 200)["decisions"]):
                break
            time.sleep(0.2)
        click("Refresh")
        page.get_by_role("button", name="Withdraw approval").wait_for(state="detached")
        check(
            all(item["state"] == "revoked" for item in mobile(parent, "history", 200)["decisions"]),
            "mobile withdrawal reflected",
        )
        print("Android private wallet linked, replay denied and withdrawal synchronized")
    click("Sign out")
    page.get_by_role("button", name="Sign in with passkey").wait_for()
    mobile(parent, "wallet", 403)
    if os.getenv("HTP_CLIENT_TLS"):
        android("Refresh")
        android("Code or session expired. Link again.", False)
    click("Sign in with passkey")
    token = pair(code(), 200)["access"]
    click("Sign out everywhere")
    page.get_by_role("button", name="Sign in with passkey").wait_for()
    mobile(token, "wallet", 403)
    print("Website passkey, consent, linking, scoped disconnect and global sign-out passed")

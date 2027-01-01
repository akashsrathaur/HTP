"""Scope tests for linked wallet and scanner. Keep all handles and references in memory."""

import os
from concurrent.futures import ThreadPoolExecutor

import httpx
from playwright.sync_api import sync_playwright

from scripts.qr_test import account, click, see
from scripts.verifier import provision


def call(key, action, target="", proof="", expected=200):
    with httpx.Client(trust_env=False) as client:
        response = client.post(
            "http://127.0.0.1:8124/api/v1/mobile",
            json={"key": key, "action": action, "target": target, "proof": proof},
        )
        if response.status_code != expected:
            raise RuntimeError(f"Unexpected status for {action}: {response.status_code}")
        if expected == 200:
            return response.json()


def pair(page, label):
    click(page, label)
    click(page, "Confirm with passkey")
    code = page.locator("code").inner_text()
    click(page, "Done")
    return call(code, "pair")


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel=os.getenv("HTP_BROWSER"))
    owner = account(browser)
    reader = account(browser)
    provision(2)
    reader.reload()
    owner.get_by_text("Passport · Not added", exact=True).click()
    for label in ("Add demo Passport", "Start demo verification", "Check demo result"):
        click(owner, label)
    wallet = pair(owner, "Link iOS wallet")
    key = wallet["token"]
    staff = pair(reader, "Link mobile scanner")
    scanner = staff["token"]
    if "wallet" in staff or not staff["scanner"] or not call(key, "security")["devices"]:
        raise RuntimeError("Incorrect link scope")
    call(scanner, "status", expected=403)
    call(scanner, "history", expected=403)
    call(scanner, "security", expected=403)
    call(key, "push_on", "android", "a" * 64, 403)
    call(key, "push_off")
    ref = call(key, "qr_issue", wallet["wallet"][0]["id"])["reference"]
    claim = "age_over_18"
    call(key, "scan", claim, ref, 403)
    call(scanner, "scan", claim, "invalid", 403)
    call(scanner, "scan", "verified_address", ref, 403)
    with ThreadPoolExecutor(2) as workers:

        def submit(_):
            try:
                return call(scanner, "scan", claim, ref)
            except RuntimeError as error:
                if str(error) != "Unexpected status for scan: 403":
                    raise

        checks = [r for r in workers.map(submit, range(2)) if r]
    if len(checks) != 1 or checks[0]["state"] != "pending" or "claim" in checks[0]:
        raise RuntimeError("Duplicate or early disclosure")
    target = checks[0]["id"]
    call(scanner, "consume", target, target, 403)
    click(owner, "Review linked request")
    see(owner, "Awaiting consent")
    click(owner, "Approve with passkey")
    see(owner, "Approved")
    for _ in range(2):
        if call(scanner, "consume", target, target)["claim"] != {claim: True}:
            raise RuntimeError("Incorrect claim")
    click(reader, "Disconnect all mobile links")
    click(reader, "Confirm with passkey")
    see(reader, "Security centre")
    call(scanner, "watch", target, expected=403)
    call(key, "disconnect")
    call(key, "status", expected=403)
    browser.close()
    print("Mobile scopes, scan race, consent, retry and lost-device unlink passed")

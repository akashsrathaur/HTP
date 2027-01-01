"""Live loopback account preview with browser-managed WebAuthn. Never print proofs or secrets."""

import os

import httpx
from playwright.sync_api import sync_playwright
from sqlalchemy import select

from backend.app.database import engine
from backend.app.schema import authenticators, devices, recovery_keys, sessions_table

ORIGIN = "http://localhost:8123"
API = "http://localhost:8124/api/v1/account"
with httpx.Client(trust_env=False) as http:
    for origin, payload, expected in [
        ("https://example.invalid", {"action": "register"}, 403),
        (ORIGIN, {"action": "email"}, 403),
        (ORIGIN, {"action": "status", "user": "other"}, 422),
        (ORIGIN, {"action": "confirm", "proof": "invalid"}, 403),
    ]:
        result = http.post(API, headers={"Origin": origin}, json=payload)
        if result.status_code != expected:
            raise RuntimeError(f"Boundary returned {result.status_code}")

with sync_playwright() as pw:
    browser = pw.chromium.launch(channel=os.getenv("HTP_BROWSER"))
    context = browser.new_context(viewport={"width": 390, "height": 844})
    page = context.new_page()
    page.set_default_timeout(7000)
    cdp = context.new_cdp_session(page)
    cdp.send("WebAuthn.enable")
    aid = cdp.send(
        "WebAuthn.addVirtualAuthenticator",
        {
            "options": {
                "protocol": "ctap2",
                "transport": "internal",
                "hasResidentKey": True,
                "hasUserVerification": True,
                "isUserVerified": True,
                "automaticPresenceSimulation": True,
            }
        },
    )["authenticatorId"]

    def click(text: str) -> None:
        print(text, flush=True)
        page.get_by_role("button", name=text, exact=True).click()

    def heading(text: str) -> None:
        page.get_by_role("heading", name=text, exact=True).wait_for()

    def inspect_view(name: str) -> None:
        if page.evaluate("document.documentElement.scrollWidth>innerWidth"):
            raise RuntimeError("Overflow")
        findings = page.evaluate(
            """async()=> (await axe.run({runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}})).violations.map(v=>v.id)"""
        )
        if findings:
            raise RuntimeError(str(findings))
        page.screenshot(path=f"build/account-{name}.png", full_page=True)

    page.goto(ORIGIN + "/account")
    page.add_script_tag(path="node_modules/axe-core/axe.min.js")
    heading("Your account")
    inspect_view("guest")
    click("Register demo account")
    heading("Confirm email")
    click("Use demo code")
    heading("Confirm mobile")
    click("Use demo code")
    click("Create my passkey")
    heading("Passkey created")
    click("Sign in")
    click("Use my passkey")
    heading("Security centre")
    inspect_view("active")
    click("Link Android wallet")
    click("Confirm with passkey")
    pair = {"action": "pair", "key": page.locator("code").inner_text()}
    click("Done")
    mobile = "http://127.0.0.1:8124/api/v1/mobile"
    with httpx.Client(trust_env=False) as phone:
        if phone.post(mobile, json=pair, headers={"Origin": ORIGIN}).status_code != 403:
            raise RuntimeError("Browser accessed mobile exchange")
        linked = phone.post(mobile, json=pair).json()
        phone_key = linked["token"]
        if linked["wallet"] or phone.post(mobile, json=pair).status_code != 403:
            raise RuntimeError("Pairing isolation")
        if phone.post(mobile, json={"action": "logout_all", "key": phone_key}).status_code != 403:
            raise RuntimeError("Wallet scope escalation")
    page.get_by_text("Passport · Not added", exact=True).click()
    click("Add demo Passport")
    click("Start demo verification")
    click("Check demo result")
    page.get_by_text("Passport · Verified", exact=True).wait_for()
    inspect_view("wallet")
    with httpx.Client(trust_env=False) as phone:
        current = phone.post(mobile, json={"action": "status", "key": phone_key}).json()["wallet"][0]
        if (
            current["status"] != "verified"
            or phone.post(
                mobile, json={"action": "retire", "key": phone_key, "target": current["id"]}
            ).status_code
            != 403
        ):
            raise RuntimeError("Mobile step-up bypass")
    click("हिन्दी")
    page.get_by_text("पासपोर्ट · सत्यापित", exact=True).wait_for()
    inspect_view("wallet-hi")
    page.set_viewport_size({"width": 1280, "height": 900})
    inspect_view("wallet-wide")
    page.set_viewport_size({"width": 390, "height": 844})
    click("English")
    click("Revoke Passport")
    click("Confirm with passkey")
    page.get_by_text("Passport · Revoked", exact=True).wait_for()
    if not any(
        c["name"] == "__Host-htp" and c["secure"] and c["httpOnly"] and c["sameSite"] == "Strict"
        for c in context.cookies()
    ):
        raise RuntimeError("Missing cookie protections")
    if page.evaluate("document.cookie.includes('__Host-htp')"):
        raise RuntimeError("Readable session")
    primary = cdp.send("WebAuthn.getCredentials", {"authenticatorId": aid})["credentials"][0]["credentialId"]
    click("Set up recovery")
    click("Confirm with passkey")
    click("Create recovery passkey")
    heading("Save your recovery key")
    secret = page.locator("code").inner_text()
    click("I saved it")
    click("Sign out everywhere")
    click("Confirm with passkey")
    heading("Your account")
    with httpx.Client(trust_env=False) as phone:
        if phone.post(mobile, json={"action": "status", "key": phone_key}).status_code != 403:
            raise RuntimeError("Mobile session survived logout-all")
    from backend.app.database import sessions
    from backend.app.device_risk import Change, SyntheticRisk

    source = engine()
    with source.connect() as tx:
        owner, original = tx.execute(select(devices.c.user_id, devices.c.id)).one()
    SyntheticRisk(sessions(source)).report(owner, original, Change.ESIM_TRANSFER)
    source.dispose()
    cdp.send("WebAuthn.removeCredential", {"authenticatorId": aid, "credentialId": primary})
    click("Recover access")
    page.locator("input").fill(secret)
    click("Continue recovery")
    click("Use recovery passkey")
    # Put the separate recovery authenticator away before signing in again.
    backup = cdp.send("WebAuthn.getCredentials", {"authenticatorId": aid})["credentials"][0]["credentialId"]
    cdp.send("WebAuthn.removeCredential", {"authenticatorId": aid, "credentialId": backup})
    click("Create replacement passkey")
    heading("Passkey created")
    with engine().connect() as db:
        for table in (authenticators, devices):
            rows = db.execute(select(table)).all()
            if len(rows) != 2 or sum(row.revoked_at is None for row in rows) != 1:
                raise RuntimeError("Replacement did not retire original access")
        if any(row.risk_ticket is not None for row in rows):
            raise RuntimeError("Replacement retained a stale device alert")
        if any(row.trusted == (row.revoked_at is not None) for row in rows):
            raise RuntimeError("Stale device trust")
        if db.scalar(select(recovery_keys.c.id)) or db.scalar(
            select(sessions_table.c.id).where(sessions_table.c.revoked_at.is_(None))
        ):
            raise RuntimeError("Surviving recovery or session")
    click("Recover access")
    page.locator("input").fill(secret)
    click("Continue recovery")
    page.get_by_role("alert").wait_for()
    if page.locator("code").count():
        raise RuntimeError("Kit replay")
    click("Sign in")
    click("Use my passkey")
    heading("Security centre")
    if os.getenv("HTP_ANDROID_TEST") == "1":
        from scripts.android_wallet import exercise

        exercise(page, click)
        page.add_script_tag(path="node_modules/axe-core/axe.min.js")
    click("Sign out")
    heading("Your account")
    if os.getenv("HTP_ANDROID_TEST") == "1":
        from scripts.android_wallet import check_logout

        check_logout()
    click("हिन्दी")
    heading("आपका खाता")
    inspect_view("hi")
    browser.close()
    with httpx.Client(trust_env=False, headers={"Origin": ORIGIN}) as client:
        for _ in range(13):
            status = client.post(API, json={"action": "recover", "key": "x" * 43}).status_code
            if status == 429:
                break
            if status != 403:
                raise RuntimeError("Unexpected recovery response")
        else:
            raise RuntimeError("No throttle")
    print("Account browser journey passed")

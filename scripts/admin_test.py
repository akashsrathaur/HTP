"""Operator workflows on an isolated local database with virtual passkeys."""

import os

from playwright.sync_api import sync_playwright

from scripts.qr_test import account, click, see
from scripts.verifier import provision


def open_desk(page, index, role):
    provision(index, role)
    page.reload()
    click(page, "Open review dashboard")
    click(page, "Confirm with passkey")
    see(page, "Operations desk")


def sign(page, label):
    click(page, label)
    click(page, "Confirm with passkey")
    see(page, "Operations desk")


def inspect(page, name, width):
    page.set_viewport_size({"width": width, "height": 850})
    if page.evaluate("document.documentElement.scrollWidth>innerWidth"):
        raise RuntimeError("Dashboard overflow")
    page.add_script_tag(path="node_modules/axe-core/axe.min.js")
    if page.evaluate(
        """async()=> (await axe.run({runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}})).violations.length"""
    ):
        raise RuntimeError("Dashboard accessibility")
    page.screenshot(path=f"build/desk-{name}.png", full_page=True)


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel=os.getenv("HTP_BROWSER"))
    user = account(browser)
    click(user, "Request wallet support")
    see(user, "support · open")
    click(user, "Report suspicious activity")
    see(user, "fraud · open")
    helpdesk = account(browser)
    open_desk(helpdesk, 2, "support")
    see(helpdesk, "support · open")
    inspect(helpdesk, "support", 375)
    sign(helpdesk, "Start review")
    sign(helpdesk, "Resolve case")
    see(helpdesk, "No open cases")
    user.reload()
    see(user, "support · resolved")
    risk = account(browser)
    open_desk(risk, 3, "risk")
    see(risk, "fraud · open")
    sign(risk, "Start review")
    sign(risk, "Request suspension")
    see(risk, "Awaiting another operator")
    inspect(risk, "risk", 1280)
    peer = account(browser)
    open_desk(peer, 4, "risk")
    sign(peer, "Reject change")
    see(peer, "Nothing pending")
    sign(peer, "Resolve case")
    sign(peer, "Open incident")
    see(peer, "incident · open")
    sign(peer, "Start review")
    sign(peer, "Resolve case")
    see(peer, "No open cases")
    from sqlalchemy import select

    from backend.app.database import engine, sessions
    from backend.app.device_risk import Change, SyntheticRisk
    from backend.app.schema import devices

    db = engine()
    with db.connect() as tx:
        uid, device = tx.execute(
            select(devices.c.user_id, devices.c.id).order_by(devices.c.created_at).limit(1)
        ).one()
    SyntheticRisk(sessions(db)).report(uid, device, Change.SECONDARY_SWAP)
    db.dispose()
    user.reload()
    see(user, "Your account")
    click(user, "Sign in")
    click(user, "Use my passkey")
    user.get_by_role("alert").filter(has_text="That request could not be verified").wait_for()
    click(risk, "Refresh counts")
    see(risk, "Device holds")
    inspect(risk, "device", 375)
    sign(risk, "Request device review")
    click(peer, "Refresh counts")
    sign(peer, "Approve change")
    see(peer, "Nothing pending")
    user.reload()
    see(user, "Your account")
    click(user, "Sign in")
    click(user, "Use my passkey")
    see(user, "Security centre")
    auditor = account(browser)
    open_desk(auditor, 5, "audit")
    see(auditor, "deny change")
    see(auditor, "incident")
    inspect(auditor, "audit", 375)
    browser.close()
    print("Support, fraud triage, independent rejection, incident and audit passed")

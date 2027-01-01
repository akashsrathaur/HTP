"""Developer lifecycle using isolated passkey accounts. Never capture secrets."""

import os

from playwright.sync_api import sync_playwright

from scripts.qr_test import account, click, see
from scripts.verifier import provision


def act(page, label):
    click(page, label)
    panel = page.locator("section[aria-label='Organization portal']")
    panel.get_by_role("button", name="Refresh organization", exact=True).wait_for()
    page.wait_for_function(
        """()=>!document.querySelector("section[aria-label='Organization portal'] button:disabled")"""
    )
    if panel.get_by_role("alert").count():
        raise RuntimeError("Operator action failed")


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel=os.getenv("HTP_BROWSER"))
    owner = account(browser)
    first = account(browser)
    peer = account(browser)
    for index, page in enumerate((first, peer), 2):
        provision(index, "reviewer")
        page.reload()
        click(page, "Open review dashboard")
        click(page, "Confirm with passkey")
        see(page, "Organization counts")

    def approve():
        see(first, "Awaiting another operator")
        click(peer, "Refresh counts")
        click(peer, "Approve change")
        click(peer, "Confirm with passkey")
        see(peer, "Nothing pending")
        act(owner, "Refresh organization")
        act(first, "Refresh organization")

    act(owner, "Organization portal")
    act(owner, "Apply for Cedar Hall")
    act(first, "Organization portal")
    act(first, "Check registry")
    act(first, "Approve organization")
    approve()
    owner.get_by_text("Developer access", exact=True).click()
    act(owner, "Register developer")
    act(owner, "Create sandbox key")
    owner.get_by_label("One-time sandbox key").wait_for()
    act(owner, "Rotate sandbox key")
    act(owner, "Revoke sandbox key")
    if owner.get_by_label("One-time sandbox key").count():
        raise RuntimeError("Secret still rendered")
    act(owner, "Request production review")
    act(first, "Refresh organization")
    act(first, "Recommend API approval")
    approve()
    see(owner, "Production review · approved")
    for width in (375, 1280):
        owner.set_viewport_size({"width": width, "height": 900})
        if owner.evaluate("document.documentElement.scrollWidth>innerWidth"):
            raise RuntimeError("Overflow")
        owner.locator("section[aria-label='Organization portal'] details").screenshot(
            path=f"build/developer-{width}.png"
        )
    browser.close()
    print("Passkey enrollment, rotation, revocation and independent API review passed")

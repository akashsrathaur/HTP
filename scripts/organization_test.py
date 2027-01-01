"""Real passkey steps on four separate synthetic preview accounts."""

import os

from playwright.sync_api import sync_playwright

from scripts.qr_test import account, click, see
from scripts.verifier import provision


def portal(page):
    return page.get_by_role("region", name="Organization portal", exact=True)


def action(page, label):
    click(page, label)
    page.locator("section[aria-label='Organization portal'] button").first.wait_for()
    page.wait_for_function(
        """()=>!document.querySelector("section[aria-label='Organization portal'] button:disabled")"""
    )
    if portal(page).get_by_role("alert").count():
        raise RuntimeError("Organization action rejected: " + label)


def check_access(page, can_scan, can_read):
    page.reload()
    see(page, "Security centre")
    if can_scan:
        page.get_by_role("button", name="Scan with camera").wait_for()
    if can_read:
        page.get_by_role("button", name="My verifier receipts").wait_for()
    action(page, "Organization portal")
    if (
        bool(page.get_by_role("button", name="Scan with camera").count()) != can_scan
        or bool(page.get_by_role("button", name="My verifier receipts").count()) != can_read
    ):
        raise RuntimeError("Incorrect verifier controls")


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel=os.getenv("HTP_BROWSER"))
    admin = account(browser)
    owner = account(browser)
    employee = account(browser)
    second = account(browser)
    provision(1, "reviewer")
    provision(4, "reviewer")
    admin.reload()
    probe = """async()=> (await fetch('http://localhost:8124/api/v1/account',
      {method:'POST',credentials:'include',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({action:'admin_view'})})).status"""
    see(admin, "Open review dashboard")
    if admin.evaluate(probe) != 403 or owner.evaluate(probe) != 403:
        raise RuntimeError("Ordinary session accessed reviewer data")
    click(admin, "Open review dashboard")
    click(admin, "Confirm with passkey")
    see(admin, "Organization counts")
    admin.screenshot(path="build/reviewer.png")
    if admin.evaluate(probe) != 200:
        raise RuntimeError("Reviewer session rejected")
    click(admin, "End review session")
    see(admin, "Security centre")
    if admin.evaluate(probe) != 403:
        raise RuntimeError("Ended session remained active")
    second.reload()
    for page in (admin, second):
        click(page, "Open review dashboard")
        click(page, "Confirm with passkey")
        see(page, "Organization counts")

    def countersign():
        see(admin, "Awaiting another operator")
        click(second, "Refresh counts")
        click(second, "Approve change")
        click(second, "Confirm with passkey")
        see(second, "Nothing pending")
        action(admin, "Refresh organization")

    for page in (admin, owner, employee):
        action(page, "Organization portal")
    action(owner, "Apply for Cedar Hall")
    owner.get_by_text("Owner · Under review").wait_for()
    action(admin, "Refresh organization")
    action(admin, "Check registry")
    see(admin, "Registry checked")
    portal(admin).screenshot(path="build/org-review.png")
    action(admin, "Approve organization")
    countersign()
    action(owner, "Refresh organization")
    action(employee, "Create staff code")
    code = portal(employee).locator("code").inner_text()
    owner.get_by_label("Staff code", exact=True).fill(code)
    action(owner, "Invite staff")
    action(employee, "Refresh organization")
    action(employee, "Accept invitation")
    check_access(employee, True, False)
    action(owner, "Refresh organization")
    action(owner, "Scan and own receipts")
    check_access(employee, True, True)
    portal(owner).screenshot(path="build/org-owner.png")
    action(owner, "Suspend employee")
    check_access(employee, False, False)
    see(employee, "Staff access suspended")
    action(owner, "Restore employee")
    check_access(employee, True, True)
    action(admin, "Suspend organization")
    countersign()
    check_access(employee, False, False)
    action(admin, "Restore organization")
    countersign()
    check_access(employee, True, True)
    action(owner, "Own receipts only")
    check_access(employee, False, True)
    browser.close()
    print("Organization review, invitation, roles and suspensions passed")

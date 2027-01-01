"""Check real production pages and disposable account privacy operations."""

import json
import os
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

from scripts.qr_test import account, click, see

base = "http://localhost:8123"
with sync_playwright() as pw, tempfile.TemporaryDirectory() as home:
    (Path(home) / "Downloads").mkdir()
    (Path(home) / "Library" / "Application Support").mkdir(parents=True)
    for engine in (pw.webkit, pw.firefox, pw.chromium):
        browser = engine.launch(
            env={**os.environ, "CFFIXED_USER_HOME": home, "HOME": home} if engine == pw.firefox else None,
            channel=os.getenv("HTP_BROWSER") if engine == pw.chromium else None,
        )
        page = browser.new_page()
        page.set_default_timeout(10000)
        errors: list[Exception] = []
        page.on("pageerror", errors.append)
        for width in (375, 1280):
            page.set_viewport_size({"width": width, "height": 850})
            page.goto(base)
            paths = page.locator("footer a").evaluate_all("links=>links.map(l=>l.pathname)")
            if len(set(paths)) != 13:
                raise RuntimeError("Missing public route")
            for path in ["/", *paths, "/account"]:
                response = page.request.get(base + path)
                page.goto(base + path)
                if not response or not response.ok or len(response.body()) > 150000:
                    raise RuntimeError("Page or HTML budget failure " + path)
                if path == "/account":
                    see(page, "Your account")
                page.locator("h1").wait_for()
                if errors or page.evaluate("document.documentElement.scrollWidth>innerWidth"):
                    raise RuntimeError(f"{engine.name} {width} {path} layout or script failure {len(errors)}")
                if path == "/":
                    page.keyboard.press("Alt+Tab" if engine == pw.webkit else "Tab")
                    if page.evaluate("document.activeElement.textContent") != "Skip to content":
                        raise RuntimeError("Missing skip link " + engine.name)
                    page.screenshot(path=f"build/public-{engine.name}-{width}.png", full_page=True)
                if engine == pw.chromium:
                    page.add_script_tag(path="node_modules/axe-core/axe.min.js")
                    issues = page.evaluate(
                        """async()=> (await axe.run({runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}})).violations.map(v=>[v.id,v.nodes.map(n=>n.target)])"""
                    )
                    if issues:
                        raise RuntimeError(f"{path} {issues}")
            print(engine.name, width, "public routes passed", flush=True)
        page.close()
        if engine != pw.chromium:
            browser.close()
    owner = account(browser)
    other = account(browser)
    owner.get_by_text("Passport · Not added", exact=True).click()
    click(owner, "Add demo Passport")
    see(owner, "Passport · Unverified")
    for page, count in ((owner, 1), (other, 0)):
        click(page, "Export my data")
        click(page, "Confirm with passkey")
        with page.expect_download() as pending:
            click(page, "Download JSON")
        data = json.loads(pending.value.path().read_text())
        pending.value.delete()
        if (
            sorted(data) != ["alerts", "decisions", "devices", "wallet"]
            or len(data["wallet"]) != count
            or any("id" in c for c in data["wallet"])
        ):
            raise RuntimeError("Invalid export scope")
        click(page, "Return to dashboard")
        see(page, "Security centre")
    for confirm in (False, True):
        owner.get_by_text("Delete account", exact=True).click()
        click(owner, "Permanently delete my account")
        click(owner, "Confirm with passkey" if confirm else "Cancel")
        see(owner, "Account deleted" if confirm else "Security centre")
    owner.reload()
    see(owner, "Your account")
    other.reload()
    see(other, "Security centre")
    browser.close()
    print("Portal export, cancellation, deletion and isolation passed")

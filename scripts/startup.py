"""Probe real builds on loopback. Run after next build and Expo export."""

import json
import os
import signal
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager

import httpx
from playwright.sync_api import Page, sync_playwright


def check_journey(page: Page, lang: str) -> None:
    model = json.loads(
        subprocess.check_output(
            [
                "node",
                "--input-type=module",
                "-e",
                "import * as m from './packages/journey/model.ts'; console.log(JSON.stringify({...m,hi:Object.fromEntries(Object.keys(m.pages).map(k=>[k,m.localPage(k,'hi')]))}))",
            ]
        )
    )
    if lang == "hi":
        page.get_by_role("button", name="हिन्दी").press("Enter")
        page.wait_for_function("document.documentElement.lang === 'hi'")
        model["pages"] = {
            k: [v["title"], v["body"], [(a["text"], a["target"]) for a in v["actions"]]]
            for k, v in model["hi"].items()
        }
    else:
        page.add_script_tag(path="node_modules/axe-core/axe.min.js")
    routes = {key: [label] for key, label in zip(model["navigation"], model["labels"][lang], strict=True)}
    queue = list(routes)
    for key in queue:
        for label, target in model["pages"][key][2]:
            if target not in routes:
                routes[target] = routes[key] + [label]
                queue.append(target)
    for key, steps in routes.items():
        for step in steps:
            page.get_by_role("button", name=step, exact=True).first.press("Enter")
        page.get_by_role("heading", name=model["pages"][key][0], exact=True).first.wait_for()
        page.wait_for_function(
            "title => document.activeElement.textContent.trim() === title",
            arg=model["pages"][key][0],
            timeout=3000,
        )
        if page.evaluate("document.documentElement.scrollWidth > innerWidth"):
            raise RuntimeError(f"Overflow on {key}")
        violations = page.evaluate("""async () => (await axe.run({
          runOnly: {type:'tag', values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}
        })).violations.map(v => [v.id,v.nodes.map(n=>n.target)])""")
        if violations:
            raise RuntimeError(f"{key}: {violations}")
    copy = model["words"][lang]

    def press(label: str) -> None:
        page.get_by_role("button", name=label, exact=True).first.press("Enter")

    for state, messages in model["situations"].items():
        press(model["labels"][lang][0])
        press(copy["states"])
        name, body = messages[int(lang == "hi")]
        press(name)
        page.get_by_text(body, exact=True).wait_for()
        if (
            state in ("loading", "disabled")
            and not page.get_by_role("button", name=model["pages"]["home"][2][0][0]).is_disabled()
        ):
            raise RuntimeError("Pending action still available")
        recovery = {
            "session": "login",
            "loading": "cancel",
            "permission": "retry",
            "error": "retry",
            "offline": "retry",
        }.get(state, "reset")
        press(copy[recovery])
        target = "login" if state == "session" else "home"
        page.get_by_role("heading", name=model["pages"][target][0], exact=True).wait_for()
    for label in routes["otp"]:
        press(label)
    press(copy["invalid"])
    page.get_by_text(copy["wrong"], exact=True).wait_for()
    press(model["pages"]["otp"][2][0][0])
    page.get_by_text(model["pages"]["passkey"][0], exact=True).wait_for()
    for label in routes["consent"]:
        press(label)
    print(lang, len(routes), "screens passed keyboard and automated accessibility checks")


@contextmanager
def serve(command: list[str], port: int, path: str = "/") -> Iterator[str]:
    url = f"http://127.0.0.1:{port}{path}"
    with subprocess.Popen(command, start_new_session=True) as process:
        try:
            for _ in range(120):
                if process.poll() is not None:
                    raise RuntimeError(f"Startup failed on {port}")
                try:
                    httpx.get(url, trust_env=False).raise_for_status()
                    break
                except httpx.ConnectError:
                    time.sleep(0.5)
            else:
                raise TimeoutError(url)
            yield url
        finally:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
                process.wait(timeout=10)


with serve(
    [sys.executable, "-m", "uvicorn", "backend.app.main:app", "--no-access-log", "--port", "8310"],
    8310,
    "/api/v1/health",
) as api:
    response = httpx.get(api, trust_env=False)
    if (
        response.json() != {"status": "ok", "mode": "preview"}
        or response.headers["cache-control"] != "no-store"
    ):
        raise RuntimeError("Invalid health response")
    print("FastAPI OK")

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(channel=os.getenv("HTP_BROWSER"))
    for port, surface in enumerate(("web", "verifier", "admin", "mobile"), 3110):
        command = [
            "pnpm",
            "--dir",
            f"apps/{surface}",
            "exec",
            "next",
            "start",
            "-H",
            "127.0.0.1",
            "-p",
            str(port),
        ]
        if surface == "mobile":
            command = [
                sys.executable,
                "-m",
                "http.server",
                str(port),
                "--bind",
                "127.0.0.1",
                "--directory",
                "apps/mobile/dist/web",
            ]
        with serve(command, port) as url:
            for width in (375, 1280):
                page = browser.new_page(viewport={"width": width, "height": 800})
                errors: list[object] = []
                page.on("pageerror", errors.append)
                page.goto(url + "/wallet" if surface == "web" else url)
                label = "Wallet" if surface == "mobile" else surface
                page.get_by_role(
                    "heading", name="Your identity" if surface == "web" else f"HTP {label}"
                ).wait_for(timeout=10000)
                page.get_by_text("SYNTHETIC DEMO" if surface == "mobile" else "Development preview").wait_for(
                    timeout=5000
                )
                if page.evaluate("document.documentElement.scrollWidth > innerWidth") or errors:
                    raise RuntimeError(f"Rendering failed for {surface} at {width}")
                page.screenshot(path=f"build/{surface}-{width}.png")
                if surface == "web":
                    page.get_by_role("link", name="Android wallet guide").press("Enter")
                    for language, title in (("en", "Link your wallet"), ("hi", "अपना वॉलेट जोड़ें")):
                        page.get_by_role("heading", name=title, exact=True).wait_for(timeout=6000)
                        page.add_script_tag(path="node_modules/axe-core/axe.min.js")
                        for summary in page.locator("summary").all():
                            summary.press("Enter")
                        if page.locator("details[open]").count() != 3 or page.evaluate(
                            "document.documentElement.scrollWidth>innerWidth"
                        ):
                            raise RuntimeError("Guide keyboard or layout failure")
                        issues = page.evaluate(
                            """async()=> (await axe.run({runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}})).violations.map(v=>v.id)"""
                        )
                        if issues or errors:
                            raise RuntimeError(f"Guide checks failed {issues}")
                        page.screenshot(path=f"build/android-guide-{language}-{width}.png", full_page=True)
                        if language == "en":
                            page.get_by_role("link", name="हिन्दी").press("Enter")
                    page.goto(url + "/wallet" if surface == "web" else url)
                if surface in ("web", "mobile"):
                    page.set_default_timeout(4000)
                    for button in (
                        "Dark mode",
                        "Show my QR",
                        "Simulate a scan",
                        "Preview the request",
                        "Decline",
                        "Return home",
                        "Review a request",
                        "Simulate approval",
                        "View activity",
                        "Profile",
                        "Privacy",
                    ):
                        control = page.get_by_role("button", name=button, exact=True)
                        control.focus()
                        control.press("Enter")
                        if button == "Preview the request":
                            page.get_by_text("Share your age status?", exact=True).wait_for()
                            page.screenshot(path=f"build/{surface}-consent-{width}.png")
                        if page.evaluate("document.documentElement.scrollWidth > innerWidth") or errors:
                            raise RuntimeError(f"Broken journey at {button}")
                    page.get_by_text("Privacy controls", exact=True).wait_for()
                    if width == 1280:
                        page.get_by_role("button", name="Light mode").press("Enter")
                    check_journey(page, "en")
                    check_journey(page, "hi")
                    page.screenshot(path=f"build/{surface}-hi-{width}.png")
                    page.clock.install()
                    page.get_by_role("button", name="मेरा क्यूआर", exact=True).press("Enter")
                    page.clock.fast_forward(61000)
                    page.get_by_text("अनुरोध समाप्त", exact=True).wait_for()
                    page.get_by_role("button", name="नया उदाहरण शुरू करें").press("Enter")
                    page.get_by_role("button", name="स्कैन का डेमो").wait_for()
                    if errors:
                        raise RuntimeError(str(errors))
                page.close()
                print(surface, width, "OK")
    browser.close()

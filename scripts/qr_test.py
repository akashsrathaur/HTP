"""Two isolated passkey accounts, in-memory video and a real process restart."""

import base64
import os
import subprocess
import sys
import time
from contextlib import contextmanager

import httpx
from playwright.sync_api import sync_playwright
from sqlalchemy import func, select

from backend.app.database import engine, socket_root
from backend.app.schema import grants, qr
from scripts.verifier import provision

URL = "http://localhost:8123/account"
API = "http://localhost:8124/api/v1/qr"


@contextmanager
def server():
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "backend.app.auth_preview:app",
            "--host",
            "127.0.0.1",
            "--port",
            "8124",
            "--no-proxy-headers",
            "--no-access-log",
        ]
    )
    try:
        with httpx.Client(trust_env=False) as http:
            for _ in range(80):
                if process.poll() is not None:
                    raise RuntimeError("API exited")
                try:
                    if http.get(API).status_code == 403:
                        break
                except httpx.ConnectError:
                    pass
                time.sleep(0.1)
            else:
                raise RuntimeError("Startup failed")
        yield
    finally:
        process.terminate()
        process.wait(timeout=15)


def click(page, label):
    print(label, flush=True)
    page.get_by_role("button", name=label, exact=True).click()


def see(page, label):
    page.get_by_text(label, exact=True).wait_for()


def account(browser):
    context = browser.new_context(viewport={"width": 390, "height": 844})
    page = context.new_page()
    page.set_default_timeout(9000)
    cdp = context.new_cdp_session(page)
    cdp.send("WebAuthn.enable")
    cdp.send(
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
    )
    page.goto(URL)
    click(page, "Register demo account")
    see(page, "Confirm email")
    click(page, "Use demo code")
    see(page, "Confirm mobile")
    click(page, "Use demo code")
    for label in ("Create my passkey", "Sign in", "Use my passkey"):
        click(page, label)
    see(page, "Security centre")
    return page


def scan(owner, reader, native=False, prior=0):
    if native:
        from scripts.android_wallet import adb, tap, transfer

        tap("Manage demo credentials")
        transfer(owner, lambda label: click(owner, label), "Link Android wallet", "Connect")
        tap("Passport · Verified")
        tap("Show disposable QR")
        time.sleep(3)
        pixels = "data:image/png;base64," + base64.b64encode(adb("exec-out", "screencap", "-p")).decode()
    else:
        click(owner, "Show QR · passport")
        see(owner, "Ready to scan")
        pixels = owner.locator("canvas").evaluate("(canvas)=>canvas.toDataURL()")
    reader.evaluate(
        """async data=>{
      const image=new Image();image.src=data;await image.decode();
      const canvas=document.createElement('canvas');canvas.width=image.width;canvas.height=image.height;
      const ctx=canvas.getContext('2d');ctx.fillStyle='white';ctx.fillRect(0,0,400,400);
      ctx.drawImage(image,0,0);
      const dataPixels=ctx.getImageData(0,0,canvas.width,canvas.height).data;
      let dark=0;
      for(let i=0;i<dataPixels.length;i+=4)if(dataPixels[i]<10&&dataPixels[i+1]<10&&dataPixels[i+2]<10)dark++;
      if(dark<canvas.width*canvas.height*0.035)throw Error("Missing dark QR modules");
      navigator.mediaDevices.getUserMedia=async ()=>{
        const stream=canvas.captureStream(10);window.track=stream.getVideoTracks()[0];
        const draw=()=>{if(window.track.readyState==='live'){ctx.drawImage(image,0,0);requestAnimationFrame(draw)}};draw();return stream;
      }
    }""",
        pixels,
    )
    click(reader, "Scan with camera")
    see(reader, "Awaiting consent")
    if native:
        click(owner, "Review linked request")
    see(owner, "Awaiting consent")
    if owner.locator("canvas").count() or owner.evaluate("document.documentElement.scrollWidth>innerWidth"):
        raise RuntimeError("Stale QR or overflow")
    owner.get_by_role("region", name="Disposable QR", exact=True).screenshot(path="build/consent-preview.png")
    if not reader.evaluate("window.track.readyState==='ended'"):
        raise RuntimeError("Camera still live")
    with engine().connect() as db:
        if db.scalar(select(func.count()).select_from(grants)) != prior:
            raise RuntimeError("Scan disclosed")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=os.getenv("HTP_BROWSER"))
        with server():
            owner = account(browser)
            reader = account(browser)
            provision(2)
            reader.reload()
            owner.get_by_text("Passport · Not added", exact=True).click()
            for label in ("Add demo Passport", "Start demo verification", "Check demo result"):
                click(owner, label)
            click(owner, "Show QR · passport")
            see(owner, "Ready to scan")
            click(owner, "Replace QR")
            click(owner, "Cancel QR")
            see(owner, "Cancelled")
            click(owner, "Close transaction")
            reader.evaluate(
                "() => { navigator.mediaDevices.getUserMedia=async()=>{throw new Error('Denied')} }"
            )
            click(reader, "Scan with camera")
            reader.locator("section [role=alert]").wait_for()
            native = os.getenv("HTP_ANDROID_TEST") == "1"
            reader.get_by_role("combobox").select_option("age_over_18")
            scan(owner, reader, native)
            owner.get_by_text("Age 18 or older", exact=False).wait_for()
            if reader.get_by_text("Synthetic result", exact=False).count():
                raise RuntimeError("Premature claim")
            click(owner, "हिन्दी")
            owner.get_by_text("आयु 18 वर्ष", exact=False).wait_for()
            owner.get_by_role("region", name="एक बार का क्यूआर", exact=True).screenshot(
                path="build/consent-hi.png"
            )
            click(owner, "English")
            reader_choice = "synthetic_credential_valid"
            click(owner, "Decline request")
            if native:
                from scripts.android_wallet import find, tap

                find("Declined")
                tap("Back to wallet")
                tap("All credentials")
            for page in (owner, reader):
                see(page, "Declined")
                click(page, "Close transaction")
            reader.get_by_role("combobox").select_option(reader_choice)
            scan(owner, reader)
            click(owner, "Approve with passkey")
            see(reader, "Approved")
            if native:
                from pathlib import Path

                from scripts.android_wallet import adb

                tap("Consent history")
                find("You approved")
                tap("Withdraw approval")
                find("Withdrawn")
                Path("build/android/history.png").write_bytes(adb("exec-out", "screencap", "-p"))
                tap("Back to credentials")
                tap("Disconnect")
            else:
                owner.reload()
                click(owner, "Consent history")
                click(owner, "Withdraw approval")
                owner.get_by_text("Revoked", exact=False).wait_for()
            see(reader, "Revoked")
            click(reader, "Close transaction")
            owner.reload()
            reader.get_by_role("combobox").select_option(reader_choice)
            scan(owner, reader)
            click(owner, "Approve with passkey")
            see(reader, "Approved")
        owner.locator("section [role=alert]").wait_for()
        root = socket_root()
        socket = root / "redis.sock"
        paused = root / "paused-qr.sock"
        socket.rename(paused)
        try:
            with server():
                dropped: list[bool] = []

                def lose(route):
                    if route.request.post_data_json["action"] == "consume":
                        result = route.fetch()
                        if result.status != 200:
                            raise RuntimeError("Consumption failed")
                        dropped.append(True)
                        route.abort()
                    else:
                        route.continue_()

                reader.route(API, lose)
                click(reader, "Complete verification")
                see(owner, "Completed")
                see(reader, "Completed")
                for page in (owner, reader):
                    page.get_by_text("Receipt ·", exact=False).wait_for()
                if dropped != [True]:
                    raise RuntimeError("Lost acknowledgement not exercised")
                with engine().connect() as db:
                    if (
                        db.scalar(select(func.count()).select_from(grants)) != 1
                        or db.scalar(select(func.count()).select_from(qr).where(qr.c.state == "consumed"))
                        != 1
                    ):
                        raise RuntimeError("Grant count")
                see(reader, "Synthetic credential was valid at completion")
                for page in (owner, reader):
                    click(page, "Close transaction")
                    click(page, "Consent history")
                see(reader, "No decisions yet")
                see(owner, "Recent decisions")
                if owner.get_by_text("You approved", exact=True).count() != 2:
                    raise RuntimeError("Decision history incomplete")
                see(owner, "You declined")
                owner.get_by_text("Wallet receipt ·", exact=False).wait_for()
                owner.get_by_role("region", name="Disposable QR", exact=True).screenshot(
                    path="build/consent-history.png"
                )
                reader.unroute(API, lose)
                reader.get_by_role("combobox").select_option("verified_name")
                scan(owner, reader, prior=1)
                owner.get_by_text("Print a visitor badge", exact=False).wait_for()
                click(owner, "Approve with passkey")
                see(reader, "Approved")
                with reader.expect_response(
                    lambda r: (
                        r.url == API
                        and r.request.method == "POST"
                        and r.request.post_data_json["action"] == "consume"
                    )
                ) as response:
                    click(reader, "Complete verification")
                if response.value.json().get("claim") != {"verified_name": "Sample Person A"}:
                    raise RuntimeError("Incorrect name projection")
                see(reader, "Synthetic result · Sample Person A")
                see(owner, "Completed")
                if owner.get_by_text("Sample Person A", exact=False).count():
                    raise RuntimeError("Result copied into owner receipt")
                click(reader, "Close transaction")
                click(reader, "My verifier receipts")
                see(reader, "My completed checks")
                if (
                    reader.get_by_text("Verifier receipt ·", exact=False).count() != 2
                    or reader.get_by_text("Sample Person A", exact=False).count()
                ):
                    raise RuntimeError("Incorrect verifier history")
                if owner.get_by_role("button", name="My verifier receipts").count():
                    raise RuntimeError("Wallet received verifier controls")
                reader.get_by_role("region", name="Disposable QR", exact=True).screenshot(
                    path="build/verifier-history.png"
                )
                print("QR browser, camera stream, restart and lost response passed")
        finally:
            paused.rename(socket)
        browser.close()

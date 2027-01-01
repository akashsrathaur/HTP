"""Local delayed response and background recovery on the dedicated HTP emulator."""

import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Thread

import httpx
from playwright.sync_api import sync_playwright

from scripts.android_wallet import adb, find, tap, transfer
from scripts.qr_test import account, click

delayed = Event()


class Delay(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        if self.path != "/api/v1/mobile":
            self.send_error(404)
            return
        length = int(self.headers["Content-Length"])
        if not 0 < length <= 48000:
            self.send_error(400)
            return
        data = self.rfile.read(length)
        time.sleep(3)
        with httpx.Client(trust_env=False) as client:
            response = client.post(
                "http://127.0.0.1:8124/api/v1/mobile",
                headers={"Content-Type": "application/json"},
                content=data,
            )
        self.send_response(response.status_code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(response.content)))
        self.end_headers()
        self.wfile.write(response.content)
        delayed.set()


with sync_playwright() as pw, ThreadingHTTPServer(("127.0.0.1", 0), Delay) as server:
    browser = pw.chromium.launch(channel=os.getenv("HTP_BROWSER"))
    page = account(browser)
    Thread(target=server.serve_forever, daemon=True).start()
    adb("reverse", "--remove", "tcp:8124")
    try:
        adb("reverse", "--no-rebind", "tcp:8124", f"tcp:{server.server_port}")
        tap("Manage demo credentials")
        transfer(page, lambda label: click(page, label), "Link Android wallet", "Connect")
        if os.getenv("HTP_BIOMETRIC") == "1":
            time.sleep(2)
            adb("emu", "finger", "touch", "2")
            time.sleep(0.5)
            adb("emu", "finger", "remove")
            time.sleep(0.5)
            adb("shell", "input", "keyevent", "KEYCODE_BACK")
            find("Wallet locked. Check the local service and link again.")
            if delayed.is_set():
                raise RuntimeError("Pair sent before local unlock")
            transfer(page, lambda label: click(page, label), "Link Android wallet", "Connect")
            time.sleep(2)
            adb("emu", "finger", "touch", "1")
            time.sleep(0.5)
            adb("emu", "finger", "remove")
        find("Consent history")
        if not delayed.is_set():
            raise RuntimeError("Latency bridge not exercised")
        adb("shell", "input", "keyevent", "KEYCODE_HOME")
        time.sleep(2)
        adb("shell", "input", "keyevent", "KEYCODE_APP_SWITCH")
        time.sleep(1.5)
        adb("shell", "input", "tap", "520", "970")
        find("Manage demo credentials")
        tap("Manage demo credentials")
        find("Mobile code")
        tap("Cancel")
        print("Delayed pairing and background lock passed")
    finally:
        adb("reverse", "--remove", "tcp:8124")
        adb("reverse", "--no-rebind", "tcp:8124", "tcp:8124")
        server.shutdown()
        browser.close()

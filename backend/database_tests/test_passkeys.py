"""Chromium's virtual authenticator supplies genuine browser ceremony responses."""

import os
import unittest
from datetime import timedelta
from unittest.mock import patch
from uuid import UUID, uuid4

from playwright.sync_api import sync_playwright
from sqlalchemy import update

from backend.app.database import engine, sessions
from backend.app.passkeys import ORIGIN, Denied, Passkeys
from backend.app.registration import Channel, Registration, SyntheticInbox
from backend.app.schema import sessions_table, users


class PasskeyTests(unittest.TestCase):
    def test_ceremonies_and_revocation(self) -> None:
        with (
            patch.dict(os.environ, {"HTP_ENV": "preview", "HTP_SYNTHETIC_AUTH": "enabled"}),
            sync_playwright() as pw,
        ):
            db = engine()
            self.addCleanup(db.dispose)
            pool = sessions(db)
            inbox = SyntheticInbox()
            reg = Registration(pool, inbox)
            auth = Passkeys(pool)
            email, mobile = uuid4(), uuid4()
            uid = reg.start(email, mobile)
            with self.assertRaises(Denied):
                auth.begin(uid, "enroll")
            pairs: list[tuple[Channel, UUID]] = [("email", email), ("mobile", mobile)]
            for channel, alias in pairs:
                cid = reg.issue(uid, channel)
                self.assertTrue(reg.verify(uid, channel, cid, inbox.take(channel, alias)))
            browser = pw.chromium.launch(channel=os.getenv("HTP_BROWSER"))
            page = browser.new_page()
            page.route(
                f"{ORIGIN}/",
                lambda route: route.fulfill(content_type="text/html", body="<title>HTP local test</title>"),
            )
            page.goto(ORIGIN)
            cdp = page.context.new_cdp_session(page)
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
            registration = auth.begin(uid, "enroll")
            proof = page.evaluate(
                """async raw => {
              const publicKey=PublicKeyCredential.parseCreationOptionsFromJSON(JSON.parse(raw));
              return JSON.stringify(await navigator.credentials.create({publicKey}));
            }""",
                registration.options,
            )
            device = auth.enroll(uid, registration.id, proof)
            with self.assertRaises(Denied):
                auth.enroll(uid, registration.id, proof)
            bad = auth.begin(uid, "login")
            with self.assertRaises(Denied):
                auth.login(uid, bad.id, "{}")

            def login() -> str:
                challenge = auth.begin(uid, "login")
                assertion = page.evaluate(
                    """async raw => {
                  const publicKey=PublicKeyCredential.parseRequestOptionsFromJSON(JSON.parse(raw));
                  return JSON.stringify(await navigator.credentials.get({publicKey}));
                }""",
                    challenge.options,
                )
                with self.assertRaises(Denied):
                    auth.login(uuid4(), challenge.id, assertion)
                handle = auth.login(uid, challenge.id, assertion)
                with self.assertRaises(Denied):
                    auth.login(uid, challenge.id, assertion)
                self.assertEqual(auth.resolve(handle), uid)
                return handle

            from http.cookies import SimpleCookie

            from fastapi import Request, Response

            from backend.app.account import FLOW, SESSION, Account, Command
            from backend.app.device_risk import Change, SyntheticRisk

            guard = SyntheticRisk(pool)
            account = Account(pool, sim_risk=guard)

            def guarded_login():
                request = Request({"type": "http", "headers": []})
                start = Response()
                options = account.command(Command(action="login"), request, start)
                cookies = SimpleCookie()
                cookies.load(start.headers.getlist("set-cookie")[-1])
                cookie = (FLOW + "=" + cookies[FLOW].value).encode()
                proof = page.evaluate(
                    """async options => JSON.stringify(await navigator.credentials.get({
                  publicKey:PublicKeyCredential.parseRequestOptionsFromJSON(options)
                }))""",
                    options["options"],
                )
                response = Response()
                account.command(
                    Command(action="signin", proof=proof),
                    Request({"type": "http", "headers": [(b"cookie", cookie)]}),
                    response,
                )
                cookies.load(response.headers.getlist("set-cookie")[-1])
                return cookies[SESSION].value

            from backend.app import admin
            from backend.database_tests.risk_fixture import propose, reviewers

            prior = guarded_login()
            self.assertEqual(auth.resolve(prior), uid)
            with self.assertRaises(Denied):
                guard.report(uid, uuid4(), Change.SWAP)
            old = guard.report(uid, device, Change.REPLACEMENT)
            with pool.begin() as tx:
                first, second = reviewers(tx)
                stale = propose(tx, first, old)
            ticket = guard.report(uid, device, Change.SWAP)
            self.assertTrue(SyntheticRisk(pool)(uid, device))
            self.assertFalse(guard(uuid4(), device))
            self.assertFalse(guard(uid, uuid4()))
            with self.assertRaises(Denied):
                auth.resolve(prior)
            with self.assertRaises(Denied), pool.begin() as tx:
                admin.change(tx, second, "accept_change", stale)
            with self.assertRaises(Denied):
                guarded_login()
            with pool.begin() as tx:
                request = propose(tx, first, ticket)
                self.assertRaises(Denied, admin.change, tx, first, "accept_change", request)
            with self.assertRaises(Denied):
                guarded_login()
            with pool.begin() as tx:
                admin.change(tx, second, "accept_change", request)
                self.assertRaises(Denied, admin.change, tx, second, "accept_change", request)
            with self.assertRaises(Denied):
                auth.resolve(prior)
            self.assertEqual(auth.resolve(guarded_login()), uid)

            a, b = login(), login()
            auth.logout(a)
            with self.assertRaises(Denied):
                auth.resolve(a)
            self.assertEqual(auth.resolve(b), uid)
            c = login()
            auth.logout(b, everywhere=True)
            for token in (b, c):
                with self.assertRaises(Denied):
                    auth.resolve(token)
            expired = login()
            with pool.begin() as tx:
                delta = timedelta(minutes=16)
                tx.execute(
                    update(sessions_table)
                    .where(sessions_table.c.user_id == uid)
                    .values(
                        created_at=sessions_table.c.created_at - delta,
                        expires_at=sessions_table.c.expires_at - delta,
                    )
                )
            with self.assertRaises(Denied):
                auth.resolve(expired)
            d = login()
            with self.assertRaises(Denied):
                auth.revoke_device(d, uuid4())
            auth.suspend(uid)
            with self.assertRaises(Denied):
                auth.resolve(d)
            with self.assertRaises(Denied):
                auth.begin(uid, "login")
            with pool.begin() as tx:
                tx.execute(update(users).where(users.c.id == uid).values(status="active"))
            with self.assertRaises(Denied):
                auth.resolve(d)
            d = login()
            auth.revoke_device(d, device)
            with self.assertRaises(Denied):
                auth.resolve(d)
            with self.assertRaises(Denied):
                auth.begin(uid, "login")
            browser.close()

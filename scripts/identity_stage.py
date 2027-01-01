"""Use a virtual authenticator to exercise the private service without a provisioning route."""

import base64
import hashlib
import os
import ssl
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import httpx
from cryptography import x509
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from playwright.sync_api import sync_playwright
from sqlalchemy import create_engine, func, insert, select, update
from sqlalchemy.orm import Session
from webauthn import generate_registration_options, options_to_json, verify_registration_response
from webauthn.helpers.structs import AuthenticatorSelectionCriteria, ResidentKeyRequirement

from backend.app import disposable, verifier, wallet
from backend.app import schema as s
from backend.app.identity import FLOW, SESSION, cache
from backend.app.managed import Settings
from backend.app.passkeys import UV, Passkeys


def require(condition, label):
    if not condition:
        raise RuntimeError("Private identity check failed: " + label)


def provision(page, origin, db):
    uid = uuid4()
    options = generate_registration_options(
        rp_id="localhost",
        rp_name="Private test",
        user_id=uid.bytes,
        user_name="test",
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.REQUIRED, user_verification=UV
        ),
    )
    proof = page.evaluate(
        """async raw => JSON.stringify(await navigator.credentials.create({
        publicKey:PublicKeyCredential.parseCreationOptionsFromJSON(JSON.parse(raw))}))""",
        options_to_json(options),
    )
    registration = verify_registration_response(
        credential=proof,
        expected_challenge=options.challenge,
        expected_origin=origin,
        expected_rp_id="localhost",
        require_user_verification=True,
    )
    with Session(db) as tx, tx.begin():

        def add(table, **fields):
            return tx.execute(insert(table).values(**fields).returning(table.c.id)).scalar_one()

        add(s.users, id=uid, status="pending")
        device = Passkeys.add_device(tx, uid, registration)
        other = add(s.users, status="active")
        second = add(s.devices, user_id=other, trusted=True)
        from datetime import timedelta

        add(s.authenticators, user_id=other, device_id=second, expires_at=func.now() + timedelta(days=1))
        outsider = Passkeys.new_session(tx, other, second)
        org = add(s.organizations, status="approved", profile_code="cedar")
        actor = add(
            s.members, user_id=other, organization_id=org, role_id=verifier.create_role(tx, org), active=True
        )
        card = wallet.enroll(tx, uid, "passport")
        wallet.operate(tx, uid, card, "submit")
        wallet.operate(tx, uid, card, "check")
        ticket = disposable.issue(tx, uid, card)
        request = disposable.scan(tx, org, actor, ticket.reference)
        disposable.decide(tx, uid, ticket.id, request, True)
        return device, outsider, str(ticket.id)


def exercise(root, db_port, api_port, cache_port):
    db = create_engine(
        "postgresql+psycopg:///postgres",
        connect_args={"host": str(root), "port": db_port},
        hide_parameters=True,
    )
    origin = f"https://localhost:{api_port}"
    context = ssl.create_default_context(cafile=str(root / "ca.pem"))
    with (
        sync_playwright() as pw,
        httpx.Client(
            base_url=origin + "/api/v1/identity/",
            headers={"Origin": origin},
            verify=context,
            trust_env=False,
            timeout=10,
        ) as client,
    ):
        certificate = x509.load_pem_x509_certificate((root / "ca.pem").read_bytes())
        spki = certificate.public_key().public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)
        pin = base64.b64encode(hashlib.sha256(spki).digest()).decode()
        browser = pw.chromium.launch(
            channel=os.getenv("HTP_BROWSER"),
            headless=os.getenv("HTP_INTERACTIVE") != "1",
            args=["--ignore-certificate-errors-spki-list=" + pin],
        )
        page = browser.new_page()
        page.route(
            origin + "/", lambda route: route.fulfill(content_type="text/html", body="<title>Local</title>")
        )
        page.goto(origin)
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
        device, outsider, key = provision(page, origin, db)

        def post(action, expected=200, data=None, **kwargs):
            result = client.post(action, json={} if data is None else data, **kwargs)
            require(
                result.status_code == expected and result.headers.get("cache-control") == "no-store",
                action + " status " + str(result.status_code),
            )
            return result.json()

        def assertion(action="begin"):
            options = post(action)
            return page.evaluate(
                """async raw => (await navigator.credentials.get({
              publicKey:PublicKeyCredential.parseRequestOptionsFromJSON(raw)})).toJSON()""",
                options,
            )

        post("wallet", 403)
        post("begin", 403, headers={"Origin": "https://wrong.invalid"})
        post("begin", 413, {"extra": "x" * 17000})
        attempt = assertion()
        flow = client.cookies[FLOW]
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(
                pool.map(
                    lambda _: client.post(
                        "finish", json={"credential": attempt}, headers={"Cookie": FLOW + "=" + flow}
                    ),
                    range(2),
                )
            )
        require(sorted(result.status_code for result in results) == [200, 403], "single login")
        session = client.cookies[SESSION]
        require(
            all(c.secure and c.has_nonstandard_attr("HttpOnly") for c in client.cookies.jar),
            "cookie security",
        )
        post("finish", 403, {"credential": attempt}, headers={"Cookie": FLOW + "=" + flow})
        require(
            post("wallet")
            == {"credentials": [{"kind": "passport", "status": "verified", "assurance": "synthetic"}]},
            "owner wallet",
        )
        post("wallet", 403, {"user": "other"})
        headers = {"Cookie": SESSION + "=" + outsider}
        require(post("wallet", headers=headers) == {"credentials": []}, "isolated wallet")
        require(post("history", headers=headers) == {"decisions": []}, "isolated history")
        post("withdraw", 403, {"transaction": key}, headers=headers)
        require(post("history")["decisions"][0]["withdraw"] == key, "approval")
        with ThreadPoolExecutor(max_workers=2) as pool:
            codes = sorted(
                pool.map(lambda _: client.post("withdraw", json={"transaction": key}).status_code, range(2))
            )
        require(codes == [200, 403], "single withdrawal")
        require(post("history")["decisions"][0]["state"] == "revoked", "revoked")
        with db.begin() as tx:
            require(tx.scalar(select(func.count()).select_from(s.grants)) == 0, "no disclosure")
            tx.execute(update(s.devices).where(s.devices.c.id == device).values(risk_ticket=uuid4()))
        post("wallet", 403)
        with db.begin() as tx:
            tx.execute(update(s.devices).where(s.devices.c.id == device).values(risk_ticket=None))
        with db.begin() as tx:
            tx.execute(
                update(s.authenticators)
                .where(s.authenticators.c.device_id == device)
                .values(revoked_at=func.clock_timestamp())
            )
        post("wallet", 403)
        with db.begin() as tx:
            tx.execute(
                update(s.authenticators).where(s.authenticators.c.device_id == device).values(revoked_at=None)
            )
        post("logout")
        post("wallet", 403, headers={"Cookie": SESSION + "=" + session})
        post("finish", data={"credential": assertion()})
        post("logout-all", 403)
        prior = client.cookies[SESSION]
        post("finish", data={"credential": assertion()})
        wrong = assertion()
        post("step-up")
        post("logout-all", 403, {"credential": wrong})
        post("logout-all", data={"credential": assertion("step-up")})
        post("wallet", 403)
        post("wallet", 403, headers={"Cookie": SESSION + "=" + prior})
        post("wallet", headers=headers)
        from scripts.private_clients import journeys

        with cache(Settings("127.0.0.1", db_port, "postgres", "127.0.0.1", cache_port, root)) as limiter:
            journeys(page, origin, db, client, device, limiter, outsider)
            limiter.set("htp:limit:" + hashlib.sha256(b"127.0.0.1").hexdigest(), 89, ex=60)
        post("wallet", headers=headers)
        post("wallet", 429, headers=headers)
        if os.getenv("HTP_INTERACTIVE") == "1":
            from scripts.private_clients import approval

            with cache(Settings("127.0.0.1", db_port, "postgres", "127.0.0.1", cache_port, root)) as limiter:
                limiter.getdel("htp:limit:" + hashlib.sha256(b"127.0.0.1").hexdigest())
            approval(db, device)
            page.goto(origin + "/private")
            input("Private demo ready. Press Enter to stop the disposable service. ")
        browser.close()
    db.dispose()
    print("Private passkey, wallet isolation, consent race, hold and revocation passed")

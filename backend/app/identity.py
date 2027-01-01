"""Private, existing-account WebAuthn boundary. No enrollment or issuer access."""

import hashlib
import json
import logging
import os
import re
import secrets
import ssl
from urllib.parse import urlsplit
from uuid import UUID

import psycopg
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from redis import Redis, RedisError
from redis.backoff import NoBackoff
from redis.retry import Retry
from sqlalchemy import create_engine, func, select, text, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool
from starlette.concurrency import run_in_threadpool
from webauthn import generate_authentication_options, options_to_json
from webauthn.helpers import base64url_to_bytes

from backend.app import claims, consent, disposable
from backend.app import schema as s
from backend.app.passkeys import UV, Denied, Passkeys, allowed
from backend.app.wallet import effective

FLOW = "__Host-htp-flow"
SESSION = "__Host-htp-session"
PREFIX = "/api/v1/identity/"


def response(data, status=200):
    if status >= 500:
        logging.getLogger("htp.identity").error('{"event":"identity_unavailable","severity":"alert"}')
    return JSONResponse(
        data, status_code=status, headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
    )


def validate_origin(origin: str) -> str:
    url = urlsplit(origin)
    host = url.hostname or ""
    if not re.fullmatch(r"[a-z0-9]+(?:[.-][a-z0-9]+)*", host) or origin != "https://" + host + (
        f":{url.port}" if url.port else ""
    ):
        raise ValueError("Canonical HTTPS origin required")
    return host


def connect(settings):
    return create_engine(
        "postgresql+psycopg://",
        poolclass=NullPool,
        hide_parameters=True,
        connect_args={
            "host": settings.database,
            "port": settings.db_port,
            "dbname": settings.db_name,
            "user": "htp_identity",
            "password": settings.secret("identity-db"),
            "sslmode": "verify-full",
            "sslrootcert": str(settings.mounts / "ca.pem"),
            "gssencmode": "disable",
            "connect_timeout": 3,
            "options": "-c statement_timeout=3000 -c lock_timeout=2000 -c search_path=pg_catalog,public",
        },
    )


def cache(settings):
    return Redis(
        host=settings.cache,
        port=settings.cache_port,
        username="htp_identity",
        password=settings.secret("identity-cache"),
        ssl=True,
        ssl_cert_reqs="required",
        ssl_check_hostname=True,
        ssl_ca_certs=str(settings.mounts / "ca.pem"),
        ssl_min_version=ssl.TLSVersion.TLSv1_2,
        socket_timeout=2,
        socket_connect_timeout=2,
        protocol=2,
        retry=Retry(NoBackoff(), 0),
    )


def check_role(tx):
    if not tx.scalar(
        text("""SELECT NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)
        AND NOT EXISTS (SELECT 1 FROM pg_auth_members WHERE member=pg_roles.oid)
        AND (SELECT ssl FROM pg_stat_ssl WHERE pid=pg_backend_pid())
        AND (SELECT version_num FROM public.alembic_version)='htp0011'
        FROM pg_roles WHERE rolname=current_user AND current_user='htp_identity'""")
    ):
        raise RuntimeError("Invalid service role or migration")


def authenticated(tx, digest):
    user = Passkeys.resolve_digest(tx, digest)
    allowed(tx, user, False)
    linked = tx.scalar(
        select(s.authenticators.c.id)
        .select_from(s.sessions_table)
        .join(s.session_handles)
        .join(s.authenticators, s.authenticators.c.device_id == s.sessions_table.c.device_id)
        .where(
            s.session_handles.c.digest == digest,
            s.authenticators.c.user_id == user,
            s.authenticators.c.revoked_at.is_(None),
            s.authenticators.c.expires_at > func.clock_timestamp(),
        )
    )
    if not linked or Passkeys.resolve_digest(tx, digest) != user:
        raise Denied
    return user


def dependencies(settings):
    with Session(connect(settings)) as tx, tx.begin():
        check_role(tx)
    with cache(settings) as store:
        return bool(store.ping())


def alias_key(code: str) -> str:
    return "htp:flow:verify:" + hashlib.sha256(code.encode()).hexdigest()


def wallet_code(tx, store, owner, action, body):
    if action == "generate" and set(body) == {"kind"} and isinstance(body["kind"], str):
        card = tx.scalar(
            select(s.credentials.c.id).where(
                s.credentials.c.user_id == owner,
                s.credentials.c.kind == body["kind"],
                s.credentials.c.status == "verified",
            )
        )
        if card is None:
            raise Denied
        ticket = disposable.issue(tx, owner, card)
        code = f"{secrets.randbelow(10**12):012d}"
        seconds = int(disposable.lifetime().total_seconds())
        if not store.set(
            alias_key(code), hashlib.sha256(ticket.reference.encode()).digest(), ex=seconds, nx=True
        ):
            raise Denied
        return response({"id": str(ticket.id), "code": code, "seconds": seconds})
    if action in {"cancel-code", "code-status"} and set(body) == {"id"} and isinstance(body["id"], str):
        key = UUID(body["id"])
        if action == "cancel-code":
            disposable.cancel(tx, owner, key)
        state = disposable.status(tx, owner, key)
        if state == "pending":
            ticket = tx.execute(select(s.qr).where(s.qr.c.id == key, s.qr.c.user_id == owner)).one()
            bound = disposable.bound(tx, ticket)
            if (
                bound.claim != claims.DEFAULT
                or bound.purpose != claims.PURPOSES[claims.DEFAULT]
                or bound.user_id != owner
            ):
                raise Denied
            return response(
                {
                    "state": state,
                    "request": str(bound.id),
                    "name": claims.describe(bound.profile_code, bound.claim)["name"],
                }
            )
        return response({"state": state})
    if action == "result" and set(body) == {"id"} and isinstance(body["id"], str):
        ticket = tx.execute(select(s.qr).where(s.qr.c.request_id == UUID(body["id"]))).first()
        if not ticket:
            raise Denied
        # Use a read-only snapshot here. Taking a request lock while holding the
        # staff session lock would invert the wallet decision's lock order.
        bound = tx.execute(select(s.requests).where(s.requests.c.id == ticket.request_id)).first()
        if not bound or disposable.binding(bound) != ticket.binding:
            raise Denied
        if not tx.scalar(
            select(s.members.c.id).where(
                s.members.c.id == bound.member_id,
                s.members.c.organization_id == bound.organization_id,
                s.members.c.user_id == owner,
                s.members.c.active,
            )
        ):
            raise Denied
        disposable.verifier(tx, bound.organization_id, bound.member_id)
        return response({"state": disposable.status(tx, ticket.user_id, ticket.id)})
    if (
        action == "scan"
        and set(body) == {"code"}
        and isinstance(body["code"], str)
        and re.fullmatch("[0-9]{12}", body["code"])
    ):
        staff = tx.execute(
            select(s.members.c.organization_id, s.members.c.id)
            .where(s.members.c.user_id == owner, s.members.c.active)
            .limit(2)
        ).all()
        if len(staff) != 1:
            raise Denied
        digest = store.get(alias_key(body["code"]))
        if not isinstance(digest, bytes):
            raise Denied
        org, actor = staff[0]
        scanned = disposable.scan_digest(tx, org, actor, digest)
        return response({"state": "pending", "id": str(scanned)})
    raise Denied


def install(api: FastAPI, settings, origin: str):
    rp = validate_origin(origin)
    rehearsal = (
        os.getenv("HTP_EXTENDED_LOCAL_TEST") == "1"
        and os.getenv("HTP_ENV") == "private-staging"
        and origin == "https://localhost:8443"
        and settings.database == settings.cache == "127.0.0.1"
    )
    mobile_seconds = 28800 if rehearsal else 300
    api.state.identity_check = lambda: dependencies(settings)

    def dispatch(action, body, cookies, peer, auth):
        if auth and (
            action
            not in {
                "wallet",
                "history",
                "withdraw",
                "disconnect",
                "generate",
                "scan",
                "cancel-code",
                "code-status",
                "result",
                "allow",
                "deny",
            }
            or len(auth) != 1
            or SESSION in cookies
        ):
            raise Denied
        try:
            available = settings.ready()
        except ValueError:
            raise RuntimeError("Credential unavailable") from None
        if not available:
            raise RuntimeError("Dependency unavailable")
        with cache(settings) as store:
            bucket = "htp:limit:" + hashlib.sha256(peer.encode()).hexdigest()
            batch = store.pipeline(transaction=True)
            batch.set(bucket, 0, nx=True, ex=60)
            batch.incr(bucket)
            if batch.execute()[1] > 90:
                return response({"error": "retry_later"}, 429)
            if action == "begin" and not body:
                with Session(connect(settings)) as tx, tx.begin():
                    check_role(tx)
                flow = secrets.token_urlsafe(32)
                challenge = secrets.token_bytes(32)
                if not store.set("htp:flow:" + flow, challenge, ex=90, nx=True):
                    raise Denied
                options = generate_authentication_options(
                    rp_id=rp, challenge=challenge, timeout=90000, user_verification=UV
                )
                result = response(json.loads(options_to_json(options)))
                result.set_cookie(FLOW, flow, max_age=90, secure=True, httponly=True, samesite="strict")
                return result
            with Session(connect(settings)) as tx, tx.begin():
                check_role(tx)
                if action == "finish":
                    flow = cookies.get(FLOW, "")
                    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", flow):
                        raise Denied
                    challenge = store.getdel("htp:flow:" + flow)
                    if not challenge or set(body) != {"credential"}:
                        raise Denied
                    proof = body["credential"]
                    if not isinstance(proof, dict) or not isinstance(proof.get("rawId"), str):
                        raise Denied
                    user = tx.scalar(
                        select(s.authenticators.c.user_id)
                        .join(s.passkeys)
                        .where(s.passkeys.c.credential == base64url_to_bytes(proof["rawId"]))
                    )
                    if not user:
                        raise Denied
                    allowed(tx, user, False)
                    device = Passkeys.verify_assertion(
                        tx, user, challenge, json.dumps(proof), origin=origin, rp=rp
                    )
                    handle = Passkeys.new_session(tx, user, device, local_rehearsal=rehearsal)
                    result = response({"authenticated": True})
                    result.delete_cookie(FLOW, secure=True, httponly=True, samesite="strict")
                    result.set_cookie(
                        SESSION,
                        handle,
                        max_age=28800 if rehearsal else 900,
                        secure=True,
                        httponly=True,
                        samesite="strict",
                    )
                    return result
                session = cookies.get(SESSION, "")
                if action == "pair":
                    if (
                        set(body) != {"code"}
                        or not isinstance(body["code"], str)
                        or not re.fullmatch("[0-9]{12}", body["code"])
                    ):
                        raise Denied
                    parent = store.getdel(
                        "htp:flow:pair:" + hashlib.sha256(body["code"].encode()).hexdigest()
                    )
                    if not isinstance(parent, bytes):
                        raise Denied
                    authenticated(tx, parent)
                    token = secrets.token_urlsafe(32)
                    if not store.set(
                        "htp:flow:mobile:" + hashlib.sha256(token.encode()).hexdigest(),
                        parent,
                        ex=mobile_seconds,
                        nx=True,
                    ):
                        raise Denied
                    decision = secrets.token_urlsafe(32)
                    store.set(
                        "htp:flow:decision-mobile:" + hashlib.sha256(token.encode()).hexdigest(),
                        hashlib.sha256(decision.encode()).digest(),
                        ex=mobile_seconds,
                    )
                    return response({"access": token, "seconds": mobile_seconds, "decision": decision})
                if auth:
                    if not re.fullmatch("Bearer [a-zA-Z0-9_-]{43}", auth[0]):
                        raise Denied
                    mobile = "htp:flow:mobile:" + hashlib.sha256(auth[0][7:].encode()).hexdigest()
                    if action == "disconnect" and not body:
                        store.getdel(mobile)
                        return response({"disconnected": True})
                    parent = store.get(mobile)
                    if not isinstance(parent, bytes):
                        raise Denied
                    owner = authenticated(tx, parent)
                    if store.get(mobile) != parent:
                        raise Denied
                else:
                    if not re.fullmatch("[a-zA-Z0-9_-]{43}", session):
                        raise Denied
                    owner = authenticated(tx, hashlib.sha256(session.encode()).digest())
                if auth and action in {"result", "generate", "scan", "cancel-code", "code-status"}:
                    return wallet_code(tx, store, owner, action, body)
                if action == "wallet" and not body:
                    now = tx.scalar(select(func.clock_timestamp()))
                    cards = tx.execute(
                        select(s.credentials.c.kind, s.credentials.c.status, s.credentials.c.expires_at)
                        .where(s.credentials.c.user_id == owner)
                        .order_by(s.credentials.c.kind)
                        .limit(100)
                    )
                    return response(
                        {
                            "credentials": [
                                {"kind": card.kind, "status": effective(card, now), "assurance": "synthetic"}
                                for card in cards
                            ]
                        }
                    )
                if action == "review" and not body:
                    rows = tx.execute(
                        select(s.qr)
                        .where(
                            s.qr.c.user_id == owner,
                            s.qr.c.state == "pending",
                            s.qr.c.expires_at > func.clock_timestamp(),
                        )
                        .order_by(s.qr.c.expires_at)
                        .limit(1)
                    ).all()
                    if not rows:
                        return response({"review": None})
                    row = rows[0]
                    req = disposable.bound(tx, row)
                    if (
                        req.claim != claims.DEFAULT
                        or req.user_id != owner
                        or req.purpose != claims.PURPOSES[claims.DEFAULT]
                    ):
                        raise Denied
                    return response(
                        {
                            "review": {
                                "id": str(row.id),
                                "name": claims.describe(req.profile_code, req.claim)["name"],
                                "expires": row.expires_at.isoformat(),
                            }
                        }
                    )
                if action in {"approve-begin", "approve", "decline"} or (
                    auth and action in {"allow", "deny"}
                ):
                    if not isinstance(body.get("id"), str):
                        raise Denied
                    ticket_id = UUID(body["id"])
                    pending_row = tx.execute(
                        select(s.qr)
                        .where(
                            s.qr.c.id == ticket_id,
                            s.qr.c.user_id == owner,
                            s.qr.c.state == "pending",
                            s.qr.c.expires_at > func.clock_timestamp(),
                        )
                        .with_for_update()
                    ).first()
                    if not pending_row:
                        raise Denied
                    req = disposable.bound(tx, pending_row)
                    if (
                        req.claim != claims.DEFAULT
                        or req.user_id != owner
                        or req.purpose != claims.PURPOSES[claims.DEFAULT]
                    ):
                        raise Denied
                    if action in {"allow", "deny"}:
                        if body.get("request") != str(req.id):
                            raise Denied
                        if action == "allow":
                            proof = body.get("proof")
                            if set(body) != {"request", "id", "proof"} or not isinstance(proof, str):
                                raise Denied
                            expected = store.get(
                                "htp:flow:decision-mobile:" + hashlib.sha256(auth[0][7:].encode()).hexdigest()
                            )
                            if not isinstance(expected, bytes) or not secrets.compare_digest(
                                expected, hashlib.sha256(proof.encode()).digest()
                            ):
                                raise Denied
                        elif set(body) != {"request", "id"}:
                            raise Denied
                        disposable.decide(tx, owner, ticket_id, req.id, action == "allow")
                        return response({"recorded": True})
                    handle = (
                        "htp:flow:decision:"
                        + hashlib.sha256(session.encode() + ticket_id.bytes + pending_row.binding).hexdigest()
                    )
                    if action == "approve-begin" and set(body) == {"id"}:
                        challenge = secrets.token_bytes(32)
                        store.set(handle, challenge, ex=60)
                        return response(
                            json.loads(
                                options_to_json(
                                    generate_authentication_options(
                                        rp_id=rp, challenge=challenge, timeout=60000, user_verification=UV
                                    )
                                )
                            )
                        )
                    if (
                        action == "approve"
                        and set(body) == {"id", "credential"}
                        and isinstance(body["credential"], dict)
                    ):
                        challenge = store.getdel(handle)
                        if not challenge:
                            raise Denied
                        Passkeys.verify_assertion(
                            tx, owner, challenge, json.dumps(body["credential"]), origin=origin, rp=rp
                        )
                    elif action != "decline" or set(body) != {"id"}:
                        raise Denied
                    disposable.decide(tx, owner, ticket_id, req.id, action == "approve")
                    return response({"recorded": True})
                if action == "history" and not body:
                    return response({"decisions": consent.history(tx, owner)})
                if (
                    action == "withdraw"
                    and set(body) == {"transaction"}
                    and isinstance(body["transaction"], str)
                ):
                    consent.withdraw(tx, owner, UUID(body["transaction"]))
                    return response({"withdrawn": True})
                if action in ("step-up", "link-begin") and not body:
                    challenge = secrets.token_bytes(32)
                    key = (
                        "htp:flow:link:" if action.startswith("link") else "htp:flow:logout:"
                    ) + hashlib.sha256(session.encode()).hexdigest()
                    store.set(key, challenge, ex=90)
                    return response(
                        json.loads(
                            options_to_json(
                                generate_authentication_options(
                                    rp_id=rp, challenge=challenge, timeout=90000, user_verification=UV
                                )
                            )
                        )
                    )
                if action in ("logout-all", "link"):
                    key = (
                        "htp:flow:link:" if action.startswith("link") else "htp:flow:logout:"
                    ) + hashlib.sha256(session.encode()).hexdigest()
                    challenge = store.getdel(key)
                    if (
                        not challenge
                        or set(body) != {"credential"}
                        or not isinstance(body["credential"], dict)
                    ):
                        raise Denied
                    Passkeys.verify_assertion(
                        tx, owner, challenge, json.dumps(body["credential"]), origin=origin, rp=rp
                    )
                    if action == "link":
                        code = f"{secrets.randbelow(10**12):012d}"
                        if not store.set(
                            "htp:flow:pair:" + hashlib.sha256(code.encode()).hexdigest(),
                            hashlib.sha256(session.encode()).digest(),
                            ex=60,
                            nx=True,
                        ):
                            raise Denied
                        return response({"code": code, "seconds": 60})
                if (action == "logout" and not body) or action == "logout-all":
                    stmt = update(s.sessions_table).where(
                        s.sessions_table.c.user_id == owner, s.sessions_table.c.revoked_at.is_(None)
                    )
                    if action == "logout":
                        stmt = stmt.where(
                            s.sessions_table.c.id
                            == select(s.session_handles.c.session_id)
                            .where(s.session_handles.c.digest == hashlib.sha256(session.encode()).digest())
                            .scalar_subquery()
                        )
                    tx.execute(stmt.values(revoked_at=func.clock_timestamp()))
                    result = response({"authenticated": False})
                    result.delete_cookie(SESSION, secure=True, httponly=True, samesite="strict")
                    return result
                raise Denied

    @api.post(PREFIX + "{action}")
    async def handle(action: str, request: Request):
        if (
            request.url.scheme != "https"
            or request.headers.getlist("origin") != [origin]
            or request.headers.getlist("host") != [urlsplit(origin).netloc]
            or request.url.query
            or request.headers.getlist("content-type") != ["application/json"]
            or action
            not in {
                "generate",
                "scan",
                "cancel-code",
                "code-status",
                "result",
                "allow",
                "deny",
                "review",
                "approve-begin",
                "approve",
                "decline",
                "pair",
                "link-begin",
                "link",
                "disconnect",
                "begin",
                "finish",
                "wallet",
                "history",
                "withdraw",
                "step-up",
                "logout",
                "logout-all",
            }
        ):
            return response({"error": "denied"}, 403)
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > 16384:
                return response({"error": "too_large"}, 413)
            raw.extend(chunk)
        try:
            body = json.loads(raw)
            if not isinstance(body, dict) or not request.client:
                raise Denied
            return await run_in_threadpool(
                dispatch,
                action,
                body,
                request.cookies,
                request.client.host,
                request.headers.getlist("authorization"),
            )
        except (Denied, ValueError, TypeError, RecursionError):
            return response({"error": "denied"}, 403)
        except (psycopg.Error, SQLAlchemyError, RedisError, OSError, RuntimeError):
            return response({"error": "unavailable"}, 503)

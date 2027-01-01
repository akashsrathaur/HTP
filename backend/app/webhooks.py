"""Synthetic v1 notification transport. Fixed ASGI destination, no outbound network."""

import asyncio
import hmac
import re
import secrets
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from time import time
from uuid import UUID, uuid4

import httpx
from fastapi import FastAPI, Request, Response

from backend.app.config import validate_environment

BODY = b'{"environment":"sandbox","type":"status.checked","version":"v1"}'
URL = "https://receiver.invalid/v1/events"


@dataclass(frozen=True, repr=False)
class SigningKey:
    secret: bytes = field(default_factory=lambda: secrets.token_bytes(32))
    audience: UUID = field(default_factory=uuid4)

    def __post_init__(self):
        if len(self.secret) != 32:
            raise ValueError("Expected a 32-byte signing key")


def headers(key: SigningKey, event: UUID, stamp: int) -> dict[str, str]:
    validate_environment()
    message = f"v1.{key.audience}.{event}.{stamp}.".encode() + BODY
    return {
        "content-type": "application/json",
        "htp-event": str(event),
        "htp-time": str(stamp),
        "htp-signature": hmac.digest(key.secret, message, "sha256").hex(),
    }


def receiver(key: SigningKey, path: Path) -> FastAPI:
    validate_environment()
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None, redirect_slashes=False)
    db = sqlite3.connect(path)
    try:
        db.execute(
            "CREATE TABLE IF NOT EXISTS inbox (audience TEXT, event TEXT, received INTEGER NOT NULL, PRIMARY KEY(audience,event))"
        )
    finally:
        db.close()

    @app.post("/v1/events")
    async def receive(request: Request):
        validate_environment()
        h = request.headers
        if (
            any(
                len(h.getlist(name)) != 1
                for name in ("htp-event", "htp-time", "htp-signature", "content-length", "content-type")
            )
            or h["content-length"] != str(len(BODY))
            or h["content-type"] != "application/json"
            or "transfer-encoding" in h
            or str(request.url) != URL
        ):
            return Response(status_code=400)
        stamp = h["htp-time"]
        sig = h["htp-signature"]
        try:
            event = UUID(h["htp-event"])
        except ValueError:
            return Response(status_code=400)
        now = int(time())
        if (
            str(event) != h["htp-event"]
            or not re.fullmatch("[1-9][0-9]{9}", stamp)
            or abs(now - int(stamp)) > 300
            or not re.fullmatch("[a-f0-9]{64}", sig)
            or await request.body() != BODY
            or not hmac.compare_digest(sig, headers(key, event, int(stamp))["htp-signature"])
        ):
            return Response(status_code=403)
        connection = sqlite3.connect(path)
        try:
            with connection:
                connection.execute("DELETE FROM inbox WHERE received < ?", (now - 86400,))
                connection.execute(
                    "INSERT INTO inbox VALUES(?,?,?) ON CONFLICT(audience,event) DO NOTHING",
                    (str(key.audience), str(event), now),
                )
        finally:
            connection.close()
        return Response(status_code=204)

    return app


class Channel:
    def __init__(self, key: SigningKey, destination: FastAPI):
        self.key = key
        self.destination = destination
        self.delivered = 0
        self.failed = 0

    async def deliver(self, event: UUID) -> bool:
        validate_environment()
        transport = httpx.ASGITransport(app=self.destination, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, follow_redirects=False) as client:
            for attempt in range(3):
                try:
                    result = await asyncio.wait_for(
                        client.post(URL, content=BODY, headers=headers(self.key, event, int(time()))),
                        timeout=1,
                    )
                    if 200 <= result.status_code < 300:
                        self.delivered += 1
                        return True
                    if result.status_code < 500 and result.status_code != 429:
                        break
                except (TimeoutError, httpx.TransportError):
                    pass
                if attempt < 2:
                    await asyncio.sleep(0.01 * (2**attempt))
        self.failed += 1
        return False

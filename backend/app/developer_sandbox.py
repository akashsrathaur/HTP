"""In-process developer API. No production issuer or real tenant data."""

import hashlib
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from threading import Lock
from time import monotonic
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, Security
from fastapi.exceptions import RequestValidationError
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteError

from backend.app.config import validate_environment
from backend.app.main import boundary, http_error, invalid
from backend.app.webhooks import Channel

SCOPES = frozenset({"status:read", "usage:read"})
bearer = HTTPBearer(auto_error=False)


class Status(BaseModel):
    environment: Literal["sandbox"] = "sandbox"
    version: Literal["v1"] = "v1"


class Organization(Status):
    profile: str


class Usage(Status):
    profile: str | None = None
    used: int
    limit: int


@dataclass(repr=False)
class Subscription:
    scopes: frozenset[str]
    expires: float
    limit: int
    used: int = 0


class Directory:
    """Only the test operator holds this capability. No management routes."""

    def __init__(self, clock: Callable[[], float] = monotonic):
        validate_environment()
        self.clock = clock
        self._lock = Lock()
        self._keys: dict[bytes, Subscription] = {}

    @staticmethod
    def _digest(token: str) -> bytes:
        return hashlib.sha256(token.encode()).digest()

    def _issue(self, subscription: Subscription) -> str:
        token = "htp_test_" + secrets.token_urlsafe(32)
        self._keys[self._digest(token)] = subscription
        return token

    def register(self, scopes: frozenset[str], limit: int = 20) -> str:
        validate_environment()
        if (
            type(scopes) is not frozenset
            or not scopes
            or not scopes <= SCOPES
            or type(limit) is not int
            or not 1 <= limit <= 100
        ):
            raise ValueError("Invalid sandbox registration")
        with self._lock:
            return self._issue(Subscription(scopes, self.clock() + 900, limit))

    def rotate(self, token: str) -> str:
        validate_environment()
        with self._lock:
            entry = self._keys.pop(self._digest(token), None)
            if not entry or self.clock() >= entry.expires:
                raise PermissionError
            return self._issue(entry)

    def revoke(self, token: str) -> None:
        with self._lock:
            self._keys.pop(self._digest(token), None)

    def charge(self, token: str, scope: str) -> Usage:
        with self._lock:
            entry = self._keys.get(self._digest(token))
            if not entry or self.clock() >= entry.expires or scope not in entry.scopes:
                raise HTTPException(403)
            if entry.used >= entry.limit:
                raise HTTPException(429)
            entry.used += 1
            return Usage(used=entry.used, limit=entry.limit)


def application(directory: Directory, *, hooks: dict[bytes, Channel] | None = None) -> FastAPI:
    validate_environment()
    app = FastAPI(
        title="HTP developer sandbox",
        version="1.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        redirect_slashes=False,
    )
    app.middleware("http")(boundary)
    app.exception_handler(StarletteError)(http_error)
    app.exception_handler(RequestValidationError)(invalid)

    def authorize(request: Request, auth: HTTPAuthorizationCredentials | None, scope: str) -> Usage:
        try:
            validate_environment()
        except RuntimeError:
            raise HTTPException(403) from None
        if (
            not auth
            or request.headers.getlist("host") != ["sandbox.invalid"]
            or len(request.headers.getlist("authorization")) != 1
            or request.url.scheme != "https"
            or not auth.credentials.startswith("htp_test_")
        ):
            raise HTTPException(403)
        return directory.charge(auth.credentials, scope)

    @app.get("/v1/status", description="Requires status:read. Charges one request.")
    async def status(
        request: Request, auth: Annotated[HTTPAuthorizationCredentials | None, Security(bearer)]
    ) -> Status:
        authorize(request, auth, "status:read")
        if auth and hooks:
            channel = hooks.get(directory._digest(auth.credentials))
            if channel:
                await channel.deliver(uuid4())
        return Status()

    @app.get(
        "/v1/usage",
        response_model_exclude_none=True,
        description="Requires usage:read. Includes this request.",
    )
    async def usage(
        request: Request, auth: Annotated[HTTPAuthorizationCredentials | None, Security(bearer)]
    ) -> Usage:
        return authorize(request, auth, "usage:read")

    @app.get(
        "/v1/organization",
        description="Requires organization:read. Returns the caller’s synthetic profile only.",
    )
    async def organization(
        request: Request, auth: Annotated[HTTPAuthorizationCredentials | None, Security(bearer)]
    ) -> Organization:
        result = authorize(request, auth, "organization:read")
        if not result.profile:
            raise HTTPException(403)
        return Organization(profile=result.profile)

    return app

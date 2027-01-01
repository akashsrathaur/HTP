"""Explicit opt-in entry point for the disposable, single-process browser demo."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from backend.app.account import ORIGIN, Account, dispatch, mobile_dispatch
from backend.app.main import boundary, http_error, invalid, lifespan
from backend.app.qr_preview import dispatch_qr
from backend.app.registration import preview_only
from backend.app.retention import sweep


@asynccontextmanager
async def startup(app: FastAPI) -> AsyncIterator[None]:
    preview_only()
    async with lifespan(app):
        app.state.account = Account(app.state.sessions)
        cleaner = asyncio.create_task(sweep(app.state.sessions))
        try:
            yield
        finally:
            cleaner.cancel()
            with suppress(asyncio.CancelledError):
                await cleaner


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=startup)
app.exception_handler(HTTPException)(http_error)
app.exception_handler(RequestValidationError)(invalid)
app.post("/api/v1/account")(dispatch)
app.post("/api/v1/qr")(dispatch_qr)
app.post("/api/v1/mobile")(mobile_dispatch)


@app.middleware("http")
async def restrict(request: Request, call_next):
    headers = request.headers
    native = request.url.path == "/api/v1/mobile"
    if not (
        request.client
        and request.client.host == "127.0.0.1"
        and headers.get("host") == ("127.0.0.1:8124" if native else "localhost:8124")
        and headers.get("origin") == (None if native else ORIGIN)
        and headers.get("content-type") == "application/json"
        and request.method == "POST"
        and not request.query_params
        and "transfer-encoding" not in headers
        and len(headers.get("content-length", "")) <= 5
        and headers.get("content-length", "").isascii()
        and headers.get("content-length", "").isdigit()
        and 0 < int(headers["content-length"]) <= 48000
    ):
        return JSONResponse({"error": "denied"}, status_code=403)
    return await call_next(request)


app.middleware("http")(boundary)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[ORIGIN],
    allow_credentials=True,
    allow_methods=["POST"],
    allow_headers=["Content-Type"],
)

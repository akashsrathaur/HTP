"""Preview API. Public endpoints expose only coarse service state."""

import json
import logging
import os
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import Depends, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from redis import Redis, RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException

from backend.app.config import validate_environment
from backend.app.database import engine, sessions, socket_root

validate_environment()
logger = logging.getLogger("htp.http")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    if not os.getenv("HTP_SERVICE_DIR"):
        yield
        return
    db = engine()
    with Redis(
        unix_socket_path=str(socket_root() / "redis.sock"), socket_connect_timeout=2, socket_timeout=2
    ) as cache:
        app.state.sessions = sessions(db)
        app.state.cache = cache
        try:
            yield
        finally:
            del app.state.sessions
            del app.state.cache
            db.dispose()


app = FastAPI(title="HTP", version="1.0", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)


def failure(request: Request, status: int) -> JSONResponse:
    code = {
        400: "invalid_request",
        403: "denied",
        429: "rate_limited",
        404: "not_found",
        405: "method_not_allowed",
        422: "invalid_request",
        503: "unavailable",
    }.get(status, "internal_error")
    return JSONResponse({"error": code, "correlation_id": request.state.cid}, status_code=status)


@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
    response = failure(request, exc.status_code)
    if exc.status_code == 405:
        response.headers["Allow"] = "GET"
    return response


@app.exception_handler(RequestValidationError)
async def invalid(request: Request, _exc: RequestValidationError) -> JSONResponse:
    return failure(request, 422)


@app.middleware("http")
async def boundary(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    request.state.cid = uuid4().hex
    response: Response
    try:
        if request.method == "GET" and (
            request.query_params
            or request.headers.get("content-length", "0") != "0"
            or "transfer-encoding" in request.headers
        ):
            response = failure(request, 400)
        else:
            response = await call_next(request)
    except (SQLAlchemyError, RedisError, TimeoutError):
        # Final transport boundary. Never serialize exceptions, SQL, URLs or header values.
        response = failure(request, 500)
    response.headers.update(
        {
            "X-Correlation-ID": request.state.cid,
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        }
    )
    route = getattr(request.scope.get("route"), "path", "unmatched")
    level = logging.ERROR if response.status_code >= 500 else logging.INFO
    logger.log(
        level,
        json.dumps({"route": route, "status": response.status_code, "correlation_id": request.state.cid}),
    )
    return response


@app.get("/api/v1/health")
def health() -> dict[str, str]:
    return {"status": "ok", "mode": "preview"}


def dependencies_ready(request: Request) -> bool:
    if not hasattr(request.app.state, "sessions"):
        return False
    try:
        with request.app.state.sessions.begin() as db:
            if db.scalar(text("SELECT version_num FROM alembic_version")) != "htp0011":
                return False
        return bool(request.app.state.cache.ping())
    except (SQLAlchemyError, RedisError):
        return False


@app.get("/api/v1/ready", responses={503: {"description": "Dependencies unavailable"}})
def ready(request: Request, available: bool = Depends(dependencies_ready)) -> Response:
    return JSONResponse({"status": "ready"}) if available else failure(request, 503)

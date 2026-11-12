"""One error body for every failure: {"error": {"code", "message", "request_id"}}."""
from __future__ import annotations

import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.errors import AppError

log = logging.getLogger("veriglyph")


def _body(request: Request, code: str, message: str, status: int) -> JSONResponse:
    rid = getattr(request.state, "request_id", "")
    return JSONResponse({"error": {"code": code, "message": message, "request_id": rid}}, status_code=status,
                        headers={"X-Request-ID": rid})


def install(app: FastAPI) -> None:
    @app.middleware("http")
    async def request_id(request: Request, call_next):  # type: ignore[no-untyped-def]
        request.state.request_id = request.headers.get("X-Request-ID", "")[:64] or uuid.uuid4().hex
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        return response

    @app.exception_handler(AppError)
    async def app_error(request: Request, exc: AppError) -> JSONResponse:
        return _body(request, exc.code, str(exc), exc.status)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return _body(request, "http_error", str(exc.detail), exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
        first = exc.errors()[0] if exc.errors() else {}
        where = ".".join(str(p) for p in first.get("loc", []))
        return _body(request, "validation_failed", f"{where}: {first.get('msg', 'invalid input')}", 422)

    @app.exception_handler(DBAPIError)
    async def database_conflict(request: Request, exc: DBAPIError) -> JSONResponse:
        """A rule the database enforces (unique key, trigger guard) refused the write: a conflict, not a crash."""
        state = getattr(exc.orig, "sqlstate", None) or ""
        if state.startswith("23") or state == "P0001":
            text = str(getattr(getattr(exc.orig, "diag", None), "message_primary", "") or "")
            retry = "this change conflicts with another update; reload and retry"
            detail = text if state == "P0001" and text else retry
            return _body(request, "conflict", detail, 409)
        return await unexpected(request, exc)

    @app.exception_handler(Exception)
    async def unexpected(request: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled error, request_id=%s", getattr(request.state, "request_id", ""))
        return _body(request, "internal_error", "internal error", 500)

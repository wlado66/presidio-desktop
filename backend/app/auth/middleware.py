"""Uwierzytelnianie każdego żądania /api (tryb serwerowy) i nagłówki bezpieczeństwa."""

from __future__ import annotations

import hmac
from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from app.auth.service import CSRF_HEADER, SESSION_COOKIE, User, load_session, station_user
from app.core.config import Mode, Settings
from app.db.session import Database

PUBLIC_PATHS = {"/api/health", "/api/auth/login", "/api/auth/me"}
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
        "object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    ),
}


def _user_from_cookie(request: Request) -> User | None:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    settings: Settings = request.app.state.settings
    db: Database = request.app.state.db
    with db.sessionmaker() as session:
        return load_session(session, token, settings)


async def auth_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    settings: Settings = request.app.state.settings
    path = request.url.path
    request.state.user = None
    if path.startswith("/api/"):
        if settings.mode == Mode.STATION:
            request.state.user = station_user()
        else:
            user = await run_in_threadpool(_user_from_cookie, request)
            request.state.user = user
            if path not in PUBLIC_PATHS:
                if user is None:
                    return JSONResponse({"detail": "Zaloguj się."}, status_code=401)
                if request.method not in SAFE_METHODS and not hmac.compare_digest(
                    request.headers.get(CSRF_HEADER, ""), user.csrf
                ):
                    return JSONResponse(
                        {"detail": "Nieprawidłowy token CSRF. Odśwież stronę."}, status_code=403
                    )
    response = await call_next(request)
    for name, value in SECURITY_HEADERS.items():
        response.headers.setdefault(name, value)
    if settings.mode == Mode.SERVER and settings.tls_enabled:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    if path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response

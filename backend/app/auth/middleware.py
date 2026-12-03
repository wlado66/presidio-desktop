"""Uwierzytelnianie każdego żądania /api i nagłówki bezpieczeństwa.

Tryb serwerowy: sesja AD i CSRF. Tryb stanowiskowy: ``StationGuard`` z launchera
(``app/auth/station.py``).
"""

from __future__ import annotations

import hmac
from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool

from app.auth.service import CSRF_HEADER, SESSION_COOKIE, User, load_session, station_user
from app.auth.station import ENTER_PARAM, ENTER_PATH, STATION_COOKIE, StationGuard
from app.core.config import Mode, Settings
from app.db.session import Database

HEALTH_PATH = "/api/health"
PUBLIC_PATHS = {HEALTH_PATH, "/api/auth/login", "/api/auth/me"}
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


def _station_check(request: Request, guard: StationGuard) -> Response | None:
    """Tryb stanowiskowy z launchera: Host, Origin, wejście tokenem i ciasteczko okna."""
    path = request.url.path
    if not guard.host_ok(request.headers.get("host")):
        return JSONResponse({"detail": "Nieprawidłowy adres usługi."}, status_code=400)
    if request.method not in SAFE_METHODS and not guard.origin_ok(request.headers.get("origin")):
        return JSONResponse({"detail": "Żądanie z obcej strony odrzucone."}, status_code=403)
    if path == ENTER_PATH:
        if request.method != "GET" or not guard.redeem(request.query_params.get(ENTER_PARAM)):
            return JSONResponse({"detail": "Nieprawidłowy token wejścia."}, status_code=403)
        response = RedirectResponse("/", status_code=303)
        response.set_cookie(
            STATION_COOKIE,
            guard.session_secret,
            httponly=True,
            samesite="strict",
            path="/",
        )
        return response
    # Ciasteczko okna wymagane wszędzie (także dla plików interfejsu), żeby żaden wariant
    # ścieżki nie ominął kontroli. Wyjątek: sonda launchera (wait_until_up).
    if path != HEALTH_PATH and not guard.session_ok(request.cookies.get(STATION_COOKIE)):
        return JSONResponse(
            {"detail": "Brak dostępu. Uruchom Anonimizator ze skrótu w menu Start."},
            status_code=401,
        )
    return None


async def auth_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    settings: Settings = request.app.state.settings
    path = request.url.path
    request.state.user = None
    guard: StationGuard | None = getattr(request.app.state, "station_guard", None)
    if settings.mode == Mode.STATION and guard is not None:
        rejected = _station_check(request, guard)
        if rejected is not None:
            for name, value in SECURITY_HEADERS.items():
                rejected.headers.setdefault(name, value)
            rejected.headers.setdefault("Cache-Control", "no-store")
            return rejected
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

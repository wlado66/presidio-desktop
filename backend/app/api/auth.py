"""Logowanie, wylogowanie i dane bieżącego użytkownika."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from app.audit import service as audit
from app.auth.service import (
    SESSION_COOKIE,
    AuthError,
    LoginThrottle,
    User,
    authenticate,
    create_session,
    end_session,
    normalize_login,
)
from app.core.config import Mode, Settings
from app.db.session import Database

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginRequest(BaseModel):
    login: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=512)


class Me(BaseModel):
    authenticated: bool
    mode: Mode
    login: str | None = None
    display_name: str | None = None
    permissions: list[str] = []
    csrf: str | None = None


def _me(user: User | None, settings: Settings) -> Me:
    if user is None:
        return Me(authenticated=False, mode=settings.mode)
    return Me(
        authenticated=True,
        mode=settings.mode,
        login=user.login,
        display_name=user.display_name,
        permissions=sorted(user.permissions),
        csrf=user.csrf or None,
    )


@router.get("/me", response_model=Me)
def me(request: Request) -> Me:
    return _me(getattr(request.state, "user", None), request.app.state.settings)


@router.post("/login", response_model=Me)
async def login(req: LoginRequest, request: Request, response: Response) -> Me:
    settings: Settings = request.app.state.settings
    db: Database = request.app.state.db
    if settings.mode != Mode.SERVER:
        raise HTTPException(400, detail="Logowanie jest używane tylko w trybie serwerowym.")
    throttle: LoginThrottle = request.app.state.login_throttle
    login_name = normalize_login(req.login)
    try:
        throttle.check(login_name)
        user = await run_in_threadpool(authenticate, req.login, req.password, settings)
    except AuthError as exc:
        if exc.status in (401, 403):
            throttle.failed(login_name)
        audit.record(db.sessionmaker, login_name or "?", "login", success=False)
        raise HTTPException(exc.status, detail=str(exc)) from exc
    throttle.reset(login_name)
    with db.sessionmaker() as session:
        token, user = create_session(session, user)
    response.set_cookie(
        SESSION_COOKIE,
        token,
        httponly=True,
        secure=settings.tls_enabled,
        samesite="strict",
        max_age=settings.session_hours * 3600,
        path="/",
    )
    audit.record(db.sessionmaker, user.login, "login")
    return _me(user, settings)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response) -> None:
    db: Database = request.app.state.db
    token = request.cookies.get(SESSION_COOKIE)
    user = getattr(request.state, "user", None)
    if token:
        with db.sessionmaker() as session:
            end_session(session, token)
    if user is not None and request.app.state.settings.mode == Mode.SERVER:
        audit.record(db.sessionmaker, user.login, "logout")
    response.delete_cookie(SESSION_COOKIE, path="/")

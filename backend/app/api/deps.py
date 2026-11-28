"""Wspólne zależności endpointów."""

from collections.abc import Iterator

from fastapi import HTTPException, Request
from presidio_analyzer import AnalyzerEngine
from presidio_anonymizer import AnonymizerEngine
from sqlalchemy.orm import Session

from app.auth.service import User
from app.db.session import Database
from app.engines.presidio_engine import EngineState, PresidioEngines


def get_session(request: Request) -> Iterator[Session]:
    db: Database = request.app.state.db
    yield from db.session()


def get_engines(request: Request) -> tuple[AnalyzerEngine, AnonymizerEngine]:
    engines: PresidioEngines = request.app.state.engines
    status = engines.status()
    if status.state != EngineState.READY or engines.analyzer is None or engines.anonymizer is None:
        raise HTTPException(503, detail="Silnik jeszcze się uruchamia albo zgłosił błąd.")
    return engines.analyzer, engines.anonymizer


def get_user(request: Request) -> User:
    """Bieżący użytkownik (ustawiony przez auth_middleware)."""
    user: User | None = getattr(request.state, "user", None)
    if user is None:
        raise HTTPException(401, detail="Zaloguj się.")
    return user


def get_owner(request: Request) -> str:
    """Właściciel plików roboczych: „local” na stanowisku, login z AD w trybie serwerowym."""
    return get_user(request).login


def get_permissions(request: Request) -> set[str]:
    return get_user(request).permissions


def require_deanonymize(request: Request) -> None:
    if "deanonymize" not in get_permissions(request):
        raise HTTPException(403, detail="Deanonimizacja wymaga uprawnienia do odszyfrowania.")


def require_admin(request: Request) -> None:
    if "admin" not in get_permissions(request):
        raise HTTPException(403, detail="Ta operacja jest dostępna tylko dla administratora.")

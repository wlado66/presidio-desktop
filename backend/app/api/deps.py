"""Wspólne zależności endpointów."""

from collections.abc import Iterator

from fastapi import HTTPException, Request
from presidio_analyzer import AnalyzerEngine
from presidio_anonymizer import AnonymizerEngine
from sqlalchemy.orm import Session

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


def get_owner() -> str:
    """Właściciel plików roboczych. Tryb stanowiskowy: jeden użytkownik lokalny.

    W trybie serwerowym (etap 6) zwróci login z AD.
    """
    return "local"


def get_permissions(request: Request) -> set[str]:
    """Uprawnienia bieżącego użytkownika.

    Tryb stanowiskowy: użytkownik lokalny ma wszystkie. Tryb serwerowy: role z grup AD
    (etap 6); do tego czasu deanonimizacja jest w nim niedostępna.
    """
    from app.core.config import Mode, Settings

    settings: Settings = request.app.state.settings
    if settings.mode == Mode.STATION:
        return {"anonymize", "deanonymize", "admin"}
    return {"anonymize"}


def require_deanonymize(request: Request) -> None:
    if "deanonymize" not in get_permissions(request):
        raise HTTPException(403, detail="Deanonimizacja wymaga uprawnienia do odszyfrowania.")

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

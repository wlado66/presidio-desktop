"""Endpointy systemowe: zdrowie usługi, stan silnika, informacje o wersji."""

from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from app import __version__
from app.api.deps import require_admin
from app.core.config import Mode, get_settings
from app.engines.presidio_engine import EngineState, PresidioEngines

router = APIRouter(prefix="/api", tags=["system"])


class HealthResponse(BaseModel):
    status: Literal["ok"]
    version: str
    mode: Mode


class EngineStatusResponse(BaseModel):
    state: EngineState
    languages: list[str]
    error: str | None


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Prosta sonda: usługa działa."""
    return HealthResponse(status="ok", version=__version__, mode=get_settings().mode)


@router.get("/engine/status", response_model=EngineStatusResponse)
def engine_status(request: Request) -> EngineStatusResponse:
    """Stan silnika Presidio (ładowanie modeli trwa po starcie)."""
    engines: PresidioEngines = request.app.state.engines
    status = engines.status()
    return EngineStatusResponse(state=status.state, languages=status.languages, error=status.error)


@router.post(
    "/engine/start",
    response_model=EngineStatusResponse,
    dependencies=[Depends(require_admin)],
)
def engine_start(request: Request) -> EngineStatusResponse:
    """Ponowne uruchomienie ładowania silnika (np. po błędzie)."""
    engines: PresidioEngines = request.app.state.engines
    engines.start_background()
    return engine_status(request)

"""Aplikacja FastAPI: API pod /api, zbudowany frontend pod /."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.api import system
from app.core.config import Settings, get_settings
from app.core.offline import enforce_offline
from app.engines.presidio_engine import PresidioEngines


def create_app(settings: Settings | None = None) -> FastAPI:
    """Buduje aplikację. Parametr settings ułatwia testy."""
    settings = settings or get_settings()
    enforce_offline()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if settings.preload_engine:
            app.state.engines.start_background()
        yield

    app = FastAPI(
        title="Anonimizator",
        version=__version__,
        lifespan=lifespan,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )
    app.state.settings = settings
    app.state.engines = PresidioEngines(settings.languages, settings.nlp_config_file)
    app.include_router(system.router)

    if settings.frontend_dist.is_dir():
        app.mount("/", StaticFiles(directory=settings.frontend_dist, html=True), name="frontend")
    return app


def run() -> None:
    """Uruchomienie serwera z linii poleceń: `anonimizator-server`."""
    import uvicorn

    settings = get_settings()
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port)

"""Aplikacja FastAPI: API pod /api, zbudowany frontend pod /."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.api import deanonymize, documents, notes, profiles, system, tables, text
from app.core.config import Settings, get_settings
from app.core.offline import enforce_offline
from app.db.session import Database, run_migrations
from app.documents import ocr
from app.engines.presidio_engine import PresidioEngines
from app.jobs.queue import JobQueue
from app.profiles.service import seed_builtin
from app.workspace.service import Workspace


def create_app(settings: Settings | None = None) -> FastAPI:
    """Buduje aplikację. Parametr settings ułatwia testy."""
    settings = settings or get_settings()
    enforce_offline()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        run_migrations(app.state.db.engine)
        with app.state.db.sessionmaker() as session:
            seed_builtin(session)
        app.state.workspace.cleanup_expired()
        if settings.preload_engine:
            app.state.engines.start_background()
        yield
        app.state.jobs.shutdown()

    app = FastAPI(
        title="Anonimizator",
        version=__version__,
        lifespan=lifespan,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )
    app.state.settings = settings
    ocr.configure(settings.tesseract_cmd, settings.ocr_languages, settings.ocr_dpi)
    app.state.engines = PresidioEngines(settings.languages, settings.nlp_config_file)
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    app.state.db = Database(settings.database_url)
    app.state.workspace = Workspace(settings.workspace_dir, settings.retention_hours)
    app.state.jobs = JobQueue(app.state.db.sessionmaker)
    app.include_router(system.router)
    app.include_router(profiles.router)
    app.include_router(text.router)
    app.include_router(documents.router)
    app.include_router(notes.router)
    app.include_router(tables.router)
    app.include_router(deanonymize.router)

    if settings.frontend_dist.is_dir():
        app.mount("/", StaticFiles(directory=settings.frontend_dist, html=True), name="frontend")
    return app


def run() -> None:
    """Uruchomienie serwera z linii poleceń: `anonimizator-server`."""
    import uvicorn

    settings = get_settings()
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port)

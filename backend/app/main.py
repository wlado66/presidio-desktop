"""Aplikacja FastAPI: API pod /api, zbudowany frontend pod /."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import Response
from starlette.types import Scope

from app import __version__
from app.api import (
    audit,
    auth,
    deanonymize,
    documents,
    notes,
    profiles,
    recognizers,
    system,
    tables,
    text,
    updates,
)
from app.auth.middleware import auth_middleware
from app.auth.service import LoginThrottle, purge_sessions
from app.auth.station import StationGuard
from app.core import safe_errors
from app.core.config import Mode, Settings, get_settings
from app.core.offline import enforce_offline
from app.db.session import Database, run_migrations
from app.documents import ocr
from app.engines.presidio_engine import PresidioEngines
from app.jobs.queue import JobQueue
from app.profiles.service import seed_builtin
from app.recognizers import custom as recognizer_settings
from app.updates.service import Updater
from app.workspace.service import Workspace


class SpaStaticFiles(StaticFiles):
    """Frontend: nieznane ścieżki (np. /tabele po odświeżeniu) dostają index.html."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            name = path.replace("\\", "/")  # Windows podaje ścieżkę z „\\”
            if exc.status_code != 404 or name.startswith("api/") or "." in name.rsplit("/", 1)[-1]:
                raise
            return await super().get_response("index.html", scope)


def create_app(
    settings: Settings | None = None, station_guard: StationGuard | None = None
) -> FastAPI:
    """Buduje aplikację. Parametr settings ułatwia testy.

    ``station_guard`` (tylko tryb stanowiskowy, podaje go launcher) chroni lokalne API przed
    stronami WWW i innymi użytkownikami komputera. Bez niego (``anonimizator-server`` przy
    pracy nad interfejsem) API stanowiska jest otwarte dla wszystkich procesów lokalnych.
    """
    settings = settings or get_settings()
    enforce_offline()
    safe_errors.install()  # dziennik bez komunikatów wyjątków (mogą zawierać dane osobowe)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        run_migrations(app.state.db.engine)
        with app.state.db.sessionmaker() as session:
            seed_builtin(session)
            recognizer_settings.reload(session)
            purge_sessions(session, settings)
        app.state.workspace.cleanup_expired()
        if settings.preload_engine:
            app.state.engines.start_background()
        with app.state.db.sessionmaker() as session:
            app.state.updater.user_enabled = updates.load_preference(session)
        app.state.updater.check_in_background()  # w tle; offline: po cichu pominięte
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
    app.state.station_guard = station_guard
    ocr.configure(settings.tesseract_cmd, settings.ocr_languages, settings.ocr_dpi)
    app.state.engines = PresidioEngines(settings.languages, settings.nlp_config_file)
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    app.state.db = Database(settings.database_url)
    app.state.workspace = Workspace(settings.workspace_dir, settings.retention_hours)
    app.state.jobs = JobQueue(app.state.db.sessionmaker)
    app.state.updater = Updater(
        repo=settings.update_repo,
        api_url=settings.update_api_url,
        current_version=__version__,
        download_dir=settings.updates_dir,
        policy_enabled=settings.update_check,
    )
    app.state.login_throttle = LoginThrottle(
        settings.max_failed_logins, settings.failed_login_window_minutes
    )
    app.middleware("http")(auth_middleware)
    app.include_router(auth.router)
    app.include_router(audit.router)
    app.include_router(system.router)
    app.include_router(profiles.router)
    app.include_router(text.router)
    app.include_router(documents.router)
    app.include_router(notes.router)
    app.include_router(tables.router)
    app.include_router(deanonymize.router)
    app.include_router(recognizers.router)
    app.include_router(updates.router)

    if settings.frontend_dist.is_dir():
        app.mount("/", SpaStaticFiles(directory=settings.frontend_dist, html=True), name="frontend")
    return app


class ServerConfigError(RuntimeError):
    pass


def check_server_settings(settings: Settings) -> None:
    """Tryb serwerowy: HTTPS i logowanie muszą być skonfigurowane przed startem."""
    if settings.mode != Mode.SERVER:
        if settings.host not in ("127.0.0.1", "localhost", "::1"):
            raise ServerConfigError(
                "Tryb stanowiskowy nie ma logowania, więc działa tylko na 127.0.0.1. "
                "Do pracy w sieci użyj trybu serwerowego (ANONIMIZATOR_MODE=server)."
            )
        return
    if not settings.tls_enabled and not settings.allow_http:
        raise ServerConfigError(
            "Tryb serwerowy wymaga HTTPS: ustaw ANONIMIZATOR_SSL_CERTFILE i "
            "ANONIMIZATOR_SSL_KEYFILE (albo ANONIMIZATOR_ALLOW_HTTP=true tylko do testów)."
        )
    for path in (settings.ssl_certfile, settings.ssl_keyfile, settings.ldap_ca_file):
        if path is not None and not path.is_file():
            raise ServerConfigError(f"Nie znaleziono pliku: {path}")
    ldap_ready = settings.ldap_url and settings.ldap_domain and settings.ldap_base_dn
    if not ldap_ready and not settings.local_admin_hash:
        raise ServerConfigError(
            "Tryb serwerowy wymaga logowania: ustaw ANONIMIZATOR_LDAP_URL, "
            "ANONIMIZATOR_LDAP_DOMAIN i ANONIMIZATOR_LDAP_BASE_DN (lub konto awaryjne)."
        )


def run() -> None:
    """Uruchomienie serwera z linii poleceń: `anonimizator-server`."""
    import sys

    import uvicorn

    if sys.argv[1:2] == ["hash-password"]:
        _hash_password_cli()
        return
    settings = get_settings()
    try:
        check_server_settings(settings)
    except ServerConfigError as exc:
        sys.exit(f"Błąd konfiguracji: {exc}")
    uvicorn.run(
        create_app(settings),
        host=settings.host,
        port=settings.port,
        ssl_certfile=str(settings.ssl_certfile) if settings.tls_enabled else None,
        ssl_keyfile=str(settings.ssl_keyfile) if settings.tls_enabled else None,
        proxy_headers=False,
        server_header=False,
    )


def _hash_password_cli() -> None:
    """`anonimizator-server hash-password`: skrót hasła konta awaryjnego (argon2)."""
    import getpass

    from app.auth.service import hash_password

    first = getpass.getpass("Hasło konta awaryjnego: ")
    if len(first) < 12:
        raise SystemExit("Hasło musi mieć co najmniej 12 znaków.")
    if getpass.getpass("Powtórz hasło: ") != first:
        raise SystemExit("Hasła się różnią.")
    print(hash_password(first))  # noqa: T201

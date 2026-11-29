"""Konfiguracja aplikacji (zmienne środowiskowe z prefiksem ANONIMIZATOR_)."""

import os
from enum import StrEnum
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Mode(StrEnum):
    """Tryb pracy aplikacji."""

    STATION = "station"
    SERVER = "server"


APP_ROOT = Path(__file__).resolve().parents[3]  # katalog instalacji (z backend/ i frontend/)


def config_files() -> tuple[Path, ...]:
    """Pliki konfiguracji: zapisany przez instalator, potem .env (deweloperski).

    Zmienne środowiskowe mają pierwszeństwo przed plikami. Ścieżkę pliku można wskazać
    w ANONIMIZATOR_CONFIG (usługa Windows: %ProgramData%\\Anonimizator\\anonimizator.env).
    """
    explicit = os.environ.get("ANONIMIZATOR_CONFIG")
    files = [Path(explicit)] if explicit else [APP_ROOT / "anonimizator.env"]
    return (*files, Path(".env"))


class Settings(BaseSettings):
    """Ustawienia odczytywane ze środowiska i pliku konfiguracji."""

    model_config = SettingsConfigDict(
        env_prefix="ANONIMIZATOR_",
        env_file=config_files(),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    mode: Mode = Mode.STATION
    host: str = "127.0.0.1"
    port: int = 8765
    # Konfiguracja silnika NLP Presidio (YAML). Puste = konfiguracja wbudowana.
    nlp_config_file: Path | None = None
    # Języki analizowanych danych.
    languages: list[str] = ["pl", "en"]
    # Ładowanie silnika przy starcie aplikacji (w testach wyłączone).
    preload_engine: bool = True
    # Katalog danych aplikacji (baza SQLite z profilami i ustawieniami).
    data_dir: Path = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Anonimizator"
    # Czas przechowywania plików roboczych (zawierają dane osobowe).
    retention_hours: int = 24
    # Maksymalny rozmiar wgrywanego pliku.
    max_upload_mb: int = 100
    # OCR (Tesseract, lokalnie): ścieżka do tesseract.exe (puste = z PATH) i języki.
    tesseract_cmd: str | None = None
    ocr_languages: str = "pol+eng"
    ocr_dpi: int = 300
    # --- Tryb serwerowy -------------------------------------------------------------
    # HTTPS: certyfikat i klucz (PEM). Bez nich tryb serwerowy nie wystartuje,
    # chyba że allow_http=true (tylko do testów w sieci izolowanej).
    ssl_certfile: Path | None = None
    ssl_keyfile: Path | None = None
    allow_http: bool = False
    # Active Directory przez LDAPS (bind na konto użytkownika).
    ldap_url: str | None = None  # np. ldaps://dc01.urzad.local
    ldap_domain: str | None = None  # sufiks UPN, np. urzad.local
    ldap_base_dn: str | None = None  # np. DC=urzad,DC=local
    ldap_ca_file: Path | None = None  # certyfikat CA kontrolera domeny (PEM)
    ldap_timeout: int = 5
    # Grupy AD → role (nazwy CN, porównanie bez wielkości liter, grupy zagnieżdżone też).
    group_users: str = "Presidio-Users"
    group_admins: str = "Presidio-Admins"
    group_deanonymize: str = "Presidio-Deanonymize"
    # Awaryjne konto lokalne administratora (hasło jako skrót argon2), domyślnie wyłączone.
    local_admin_user: str = "admin-awaryjny"
    local_admin_hash: str | None = None
    # Sesja: ważność od ostatniej aktywności, limit nieudanych logowań.
    session_hours: int = 8
    max_failed_logins: int = 5
    failed_login_window_minutes: int = 15
    # --- Aktualizacje (GitHub Releases) ----------------------------------------------
    # Jedyne połączenie z internetem w czasie działania: zapytanie o najnowszą wersję
    # (decyzja właściciela 29.11.2026). false = wyłączone przez administratora
    # (instalator: /UPDATECHECK=0, np. Intune/GPO); użytkownik nie może go wtedy włączyć.
    update_check: bool = True
    update_repo: str = "wlado66/presidio-desktop"  # jedyne miejsce z adresem repozytorium
    update_api_url: str = "https://api.github.com"
    # Katalog ze zbudowanym frontendem (frontend/dist).
    frontend_dist: Path = APP_ROOT / "frontend" / "dist"

    @property
    def workspace_dir(self) -> Path:
        return self.data_dir / "robocze"

    @property
    def updates_dir(self) -> Path:
        return self.data_dir / "aktualizacje"

    @property
    def tls_enabled(self) -> bool:
        return self.ssl_certfile is not None and self.ssl_keyfile is not None

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.data_dir / 'anonimizator.db'}"


@lru_cache
def get_settings() -> Settings:
    """Zwraca ustawienia (pamięć podręczna na czas działania procesu)."""
    return Settings()

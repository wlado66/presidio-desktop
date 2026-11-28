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


class Settings(BaseSettings):
    """Ustawienia odczytywane ze środowiska."""

    model_config = SettingsConfigDict(env_prefix="ANONIMIZATOR_", env_file=".env", extra="ignore")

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
    # Katalog ze zbudowanym frontendem (frontend/dist).
    frontend_dist: Path = Path(__file__).resolve().parents[3] / "frontend" / "dist"

    @property
    def workspace_dir(self) -> Path:
        return self.data_dir / "robocze"

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.data_dir / 'anonimizator.db'}"


@lru_cache
def get_settings() -> Settings:
    """Zwraca ustawienia (pamięć podręczna na czas działania procesu)."""
    return Settings()

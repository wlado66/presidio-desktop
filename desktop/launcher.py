"""Uruchamia backend na 127.0.0.1 (wolny port) i otwiera okno WebView2 (pywebview)."""

from __future__ import annotations

import logging
import logging.handlers
import os
import socket
import sys
import threading
import time
import urllib.request
from collections.abc import Callable
from pathlib import Path

import uvicorn

from app.auth.station import StationGuard
from app.core.config import Mode, get_settings
from app.main import create_app
from app.updates.service import Updater


def _start_detached(path: str) -> None:
    """Uruchamia instalator przez powłokę Windows (prośba UAC o uprawnienia administratora)."""
    os.startfile(path)  # type: ignore[attr-defined]  # noqa: S606 – zweryfikowany instalator


logger = logging.getLogger("anonimizator.launcher")

LOG_FILE_NAME = "anonimizator.log"

# Opcje okna pywebview. text_select=True jest konieczne: domyślnie (False) pywebview dokleja
# do strony `body { user-select: none }`, co blokuje zaznaczanie tekstu myszą, a z nim
# menu podręczne ręcznej korekty wykryć (prawy przycisk, Shift+F10).
WINDOW_OPTIONS: dict[str, object] = {
    "width": 1280,
    "height": 820,
    "min_size": (960, 640),
    "text_select": True,
}


def setup_logging(log_dir: Path) -> Path:
    """Dziennik techniczny do pliku (okno nie ma konsoli): <data_dir>/logi/anonimizator.log.

    Zawiera tylko zdarzenia i błędy programu, bez treści dokumentów i wykrytych wartości.
    """
    log_dir.mkdir(parents=True, exist_ok=True)
    path = log_dir / LOG_FILE_NAME
    handler = logging.handlers.RotatingFileHandler(
        path, maxBytes=2_000_000, backupCount=3, encoding="utf-8"
    )
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s [%(threadName)s] %(name)s: %(message)s")
    )
    root = logging.getLogger()
    root.addHandler(handler)
    root.setLevel(logging.INFO)

    def log_uncaught(exc_type, exc, tb):  # type: ignore[no-untyped-def]
        logger.critical("Nieobsłużony błąd", exc_info=(exc_type, exc, tb))

    sys.excepthook = log_uncaught
    return path


def find_free_port() -> int:
    """Zwraca wolny port na interfejsie lokalnym."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def wait_until_up(url: str, timeout: float = 30.0) -> bool:
    """Czeka, aż backend odpowie na /api/health."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f"{url}/api/health", timeout=1) as resp:  # noqa: S310
                if resp.status == 200:
                    return True
        except OSError:
            time.sleep(0.2)
    return False


class DesktopApi:
    """Funkcje okna dostępne z interfejsu (window.pywebview.api): natywne okna wyboru plików
    i instalacja pobranej aktualizacji.

    Ścieżki trafiają potem do backendu, który czyta oryginały wyłącznie do odczytu.

    Pola trzymamy z podkreśleniem: pywebview przegląda rekurencyjnie wszystkie publiczne
    atrybuty js_api. Publiczne `window` (obiekt okna z formularzem WinForms) zawieszało
    aplikację na ekranie „Sprawdzanie sesji…” (okno „Nie odpowiada”).
    """

    def __init__(self, updater: Updater | None = None) -> None:
        self._window: object | None = None
        self._updater = updater
        self._pending_installer: Path | None = None

    def _attach_window(self, window: object) -> None:
        """Wiąże API z oknem (wywoływane z Pythona po create_window)."""
        self._window = window

    def install_update(self) -> bool:
        """Zamyka okno; instalator uruchamia się po zamknięciu aplikacji (run_pending_installer).

        Ścieżki nie przyjmujemy z interfejsu: bierzemy wyłącznie instalator pobrany przez
        backend i sprawdzony sumą SHA-256 z wydania.
        """
        installer = self._updater.verified_installer() if self._updater else None
        if installer is None:
            return False
        self._pending_installer = installer
        if self._window is not None:
            self._window.destroy()  # type: ignore[attr-defined]
        return True

    def run_pending_installer(self, start: Callable[[str], None] | None = None) -> bool:
        """Po zamknięciu okna: ponowna kontrola sumy i uruchomienie instalatora (UAC, kreator)."""
        if self._pending_installer is None or self._updater is None:
            return False
        installer = self._updater.verified_installer()
        if installer is None or installer != self._pending_installer:
            return False
        (start or _start_detached)(str(installer))
        return True

    def pick_files(self, kind: str = "documents") -> list[str]:
        """Okno wyboru plików; kind="images" (ekran Obrazy) ustawia obrazy jako pierwszy filtr."""
        import webview

        if self._window is None:
            return []
        documents = "Dokumenty (*.docx;*.xlsx;*.pdf;*.zipx;*.zip;*.txt;*.csv;*.xml)"
        images = "Obrazy (*.png;*.jpg;*.jpeg;*.tif;*.tiff;*.bmp)"
        first, second = (images, documents) if kind == "images" else (documents, images)
        result = self._window.create_file_dialog(  # type: ignore[attr-defined]
            webview.FileDialog.OPEN,
            allow_multiple=True,
            file_types=(first, second, "Wszystkie pliki (*.*)"),
        )
        return list(result or [])

    def pick_folder(self) -> str | None:
        import webview

        if self._window is None:
            return None
        result = self._window.create_file_dialog(webview.FileDialog.FOLDER)  # type: ignore[attr-defined]
        return result[0] if result else None


def main() -> None:
    """Punkt wejścia trybu stanowiskowego: `anonimizator`."""
    import webview  # pywebview; na Windows 11 używa WebView2 (Edge Chromium)

    settings = get_settings().model_copy(update={"mode": Mode.STATION, "host": "127.0.0.1"})
    log_path = setup_logging(settings.data_dir / "logi")
    logger.info("Start aplikacji (tryb stanowiskowy), dziennik: %s", log_path)
    port = find_free_port()
    guard = StationGuard(port=port)  # tokeny tylko w pamięci tego procesu
    app = create_app(settings, station_guard=guard)
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", log_config=None)
    )
    thread = threading.Thread(target=server.run, name="backend", daemon=True)
    thread.start()

    url = f"http://127.0.0.1:{port}"
    if not wait_until_up(url):
        logger.error("Usługa nie odpowiedziała na %s/api/health w ciągu 30 s", url)
        raise SystemExit("Backend nie uruchomił się w wyznaczonym czasie.")
    logger.info("Usługa gotowa na porcie %s", port)

    api = DesktopApi(app.state.updater)
    window = webview.create_window(
        "Anonimizator",
        guard.enter_url(),
        js_api=api,
        **WINDOW_OPTIONS,  # type: ignore[arg-type]
    )
    api._attach_window(window)
    webview.start(gui="edgechromium")
    logger.info("Okno zamknięte")
    server.should_exit = True
    thread.join(timeout=5)
    # Aktualizacja: instalator dopiero po zamknięciu okna i backendu (pliki aplikacji wolne).
    api.run_pending_installer()


if __name__ == "__main__":
    main()

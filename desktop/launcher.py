"""Uruchamia backend na 127.0.0.1 (wolny port) i otwiera okno WebView2 (pywebview)."""

from __future__ import annotations

import os
import socket
import threading
import time
import urllib.request
from collections.abc import Callable
from pathlib import Path

import uvicorn

from app.core.config import Mode, get_settings
from app.main import create_app
from app.updates.service import Updater


def _start_detached(path: str) -> None:
    """Uruchamia instalator przez powłokę Windows (prośba UAC o uprawnienia administratora)."""
    os.startfile(path)  # type: ignore[attr-defined]  # noqa: S606 – zweryfikowany instalator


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
    """

    def __init__(self, updater: Updater | None = None) -> None:
        self.window: object | None = None
        self.updater = updater
        self.pending_installer: Path | None = None

    def install_update(self) -> bool:
        """Zamyka okno; instalator uruchamia się po zamknięciu aplikacji (run_pending_installer).

        Ścieżki nie przyjmujemy z interfejsu: bierzemy wyłącznie instalator pobrany przez
        backend i sprawdzony sumą SHA-256 z wydania.
        """
        installer = self.updater.verified_installer() if self.updater else None
        if installer is None:
            return False
        self.pending_installer = installer
        if self.window is not None:
            self.window.destroy()  # type: ignore[attr-defined]
        return True

    def run_pending_installer(self, start: Callable[[str], None] | None = None) -> bool:
        """Po zamknięciu okna: ponowna kontrola sumy i uruchomienie instalatora (UAC, kreator)."""
        if self.pending_installer is None or self.updater is None:
            return False
        installer = self.updater.verified_installer()
        if installer is None or installer != self.pending_installer:
            return False
        (start or _start_detached)(str(installer))
        return True

    def pick_files(self) -> list[str]:
        import webview

        if self.window is None:
            return []
        result = self.window.create_file_dialog(  # type: ignore[attr-defined]
            webview.FileDialog.OPEN,
            allow_multiple=True,
            file_types=(
                "Dokumenty (*.docx;*.xlsx;*.pdf;*.zipx;*.zip;*.txt;*.csv;*.xml)",
                "Obrazy (*.png;*.jpg;*.jpeg;*.tif;*.tiff;*.bmp)",
                "Wszystkie pliki (*.*)",
            ),
        )
        return list(result or [])

    def pick_folder(self) -> str | None:
        import webview

        if self.window is None:
            return None
        result = self.window.create_file_dialog(webview.FileDialog.FOLDER)  # type: ignore[attr-defined]
        return result[0] if result else None


def main() -> None:
    """Punkt wejścia trybu stanowiskowego: `anonimizator`."""
    import webview  # pywebview; na Windows 11 używa WebView2 (Edge Chromium)

    settings = get_settings().model_copy(update={"mode": Mode.STATION, "host": "127.0.0.1"})
    port = find_free_port()
    app = create_app(settings)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, name="backend", daemon=True)
    thread.start()

    url = f"http://127.0.0.1:{port}"
    if not wait_until_up(url):
        raise SystemExit("Backend nie uruchomił się w wyznaczonym czasie.")

    api = DesktopApi(app.state.updater)
    api.window = webview.create_window(
        "Anonimizator", url, width=1280, height=820, min_size=(960, 640), js_api=api
    )
    webview.start(gui="edgechromium")
    server.should_exit = True
    thread.join(timeout=5)
    # Aktualizacja: instalator dopiero po zamknięciu okna i backendu (pliki aplikacji wolne).
    api.run_pending_installer()


if __name__ == "__main__":
    main()

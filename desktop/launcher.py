"""Uruchamia backend na 127.0.0.1 (wolny port) i otwiera okno WebView2 (pywebview)."""

from __future__ import annotations

import socket
import threading
import time
import urllib.request

import uvicorn

from app.core.config import Mode, get_settings
from app.main import create_app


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


def main() -> None:
    """Punkt wejścia trybu stanowiskowego: `anonimizator`."""
    import webview  # pywebview; na Windows 11 używa WebView2 (Edge Chromium)

    settings = get_settings().model_copy(update={"mode": Mode.STATION, "host": "127.0.0.1"})
    port = find_free_port()
    server = uvicorn.Server(
        uvicorn.Config(create_app(settings), host="127.0.0.1", port=port, log_level="warning")
    )
    thread = threading.Thread(target=server.run, name="backend", daemon=True)
    thread.start()

    url = f"http://127.0.0.1:{port}"
    if not wait_until_up(url):
        raise SystemExit("Backend nie uruchomił się w wyznaczonym czasie.")

    webview.create_window("Anonimizator", url, width=1280, height=820, min_size=(960, 640))
    webview.start(gui="edgechromium")
    server.should_exit = True
    thread.join(timeout=5)


if __name__ == "__main__":
    main()

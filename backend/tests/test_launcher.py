import inspect
import logging
import sys
from pathlib import Path

import pytest
from desktop.launcher import WINDOW_OPTIONS, DesktopApi, find_free_port, setup_logging


def test_window_allows_text_selection() -> None:
    """Bez text_select=True pywebview blokuje zaznaczanie (user-select: none), a z nim
    menu podręczne ręcznej korekty wykryć."""
    assert WINDOW_OPTIONS["text_select"] is True


def test_window_options_accepted_by_pywebview() -> None:
    webview = pytest.importorskip("webview")
    params = inspect.signature(webview.create_window).parameters
    assert set(WINDOW_OPTIONS) <= set(params)


def test_find_free_port_is_valid() -> None:
    port = find_free_port()
    assert 1024 <= port <= 65535


def test_js_api_exposes_only_methods(tmp_path: Path) -> None:
    """pywebview przegląda rekurencyjnie publiczne atrybuty js_api. Publiczny obiekt okna
    (formularz WinForms) zawieszał start aplikacji na „Sprawdzanie sesji…”."""
    api = DesktopApi(None)
    api._attach_window(object())
    public = {name: getattr(api, name) for name in dir(api) if not name.startswith("_")}
    assert public, "API okna powinno udostępniać metody"
    for name, attr in public.items():
        assert inspect.ismethod(attr), f"{name} nie może być publicznym atrybutem js_api"


def test_setup_logging_writes_file(tmp_path: Path) -> None:
    root = logging.getLogger()
    before = list(root.handlers)
    try:
        path = setup_logging(tmp_path / "logi")
        logging.getLogger("anonimizator.test").warning("próba dziennika")
        for handler in root.handlers:
            handler.flush()
        assert path.name == "anonimizator.log"
        assert "próba dziennika" in path.read_text(encoding="utf-8")
    finally:
        for handler in root.handlers:
            if handler not in before:
                root.removeHandler(handler)
                handler.close()
        sys.excepthook = sys.__excepthook__

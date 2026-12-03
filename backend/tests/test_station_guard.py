"""Ochrona lokalnego API stanowiska (StationGuard): strony WWW i inni użytkownicy komputera
nie mogą korzystać z API, które słucha na 127.0.0.1."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.auth.station import ENTER_PATH, STATION_COOKIE, StationGuard
from app.core.config import Mode, Settings
from app.main import create_app

PORT = 54321
BASE = f"http://127.0.0.1:{PORT}"


@pytest.fixture
def guard() -> StationGuard:
    return StationGuard(port=PORT)


@pytest.fixture
def app(tmp_path: Path, guard: StationGuard):  # type: ignore[no-untyped-def]
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html>app</html>", encoding="utf-8")
    settings = Settings(
        mode=Mode.STATION,
        preload_engine=False,
        update_check=False,
        frontend_dist=dist,
        data_dir=tmp_path / "dane",
    )
    return create_app(settings, station_guard=guard)


@pytest.fixture
def window(app, guard: StationGuard) -> Iterator[TestClient]:  # type: ignore[no-untyped-def]
    """Okno aplikacji: wchodzi adresem startowym z launchera i dostaje ciasteczko."""
    with TestClient(app, base_url=BASE) as client:
        resp = client.get(guard.enter_url().removeprefix(BASE), follow_redirects=False)
        assert resp.status_code == 303
        assert resp.headers["location"] == "/"
        cookie = resp.headers["set-cookie"].lower()
        assert "httponly" in cookie
        assert "samesite=strict" in cookie
        yield client


@pytest.fixture
def stranger(app) -> Iterator[TestClient]:  # type: ignore[no-untyped-def]
    """Inny proces lokalny lub strona WWW: zna port, ale nie zna tokenu."""
    with TestClient(app, base_url=BASE) as client:
        yield client


def test_window_has_full_access(window: TestClient) -> None:
    assert window.get("/api/auth/me").status_code == 200
    assert window.get("/api/profiles").status_code == 200
    assert window.get("/").status_code == 200
    resp = window.post("/api/text/analyze", json={"text": "x"}, headers={"Origin": BASE})
    assert resp.status_code != 401 and resp.status_code != 403


def test_health_is_public_for_launcher(stranger: TestClient) -> None:
    assert stranger.get("/api/health").status_code == 200


@pytest.mark.parametrize(
    "path",
    ["/api/auth/me", "/api/profiles", "/api/documents", "/api/docs", "/api/openapi.json", "/"],
)
def test_without_cookie_everything_is_refused(stranger: TestClient, path: str) -> None:
    assert stranger.get(path).status_code == 401


def test_stranger_cannot_open_local_files(stranger: TestClient, tmp_path: Path) -> None:
    """Najgroźniejsze w trybie stanowiska: odczyt dowolnego pliku użytkownika po ścieżce."""
    src = tmp_path / "a.txt"
    src.write_text("Jan Kowalski", encoding="utf-8")
    resp = stranger.post("/api/documents/open-path", json={"path": str(src)})
    assert resp.status_code == 401
    assert "Kowalski" not in resp.text


def test_path_variants_do_not_bypass(stranger: TestClient) -> None:
    for path in ["//api/profiles", "/API/profiles", "/api/./profiles", "/index.html"]:
        assert stranger.get(path).status_code == 401, path


def test_wrong_cookie_is_refused(stranger: TestClient) -> None:
    stranger.cookies.set(STATION_COOKIE, "zgadywanie")
    assert stranger.get("/api/profiles").status_code == 401


def test_enter_token_is_single_use(window: TestClient, guard: StationGuard) -> None:
    """Po wejściu okna token jest zużyty; podsłuchany adres startowy nic nie daje."""
    with TestClient(window.app, base_url=BASE) as other:
        resp = other.get(guard.enter_url().removeprefix(BASE), follow_redirects=False)
        assert resp.status_code == 403
        assert STATION_COOKIE not in resp.headers.get("set-cookie", "")
        assert other.get("/api/profiles").status_code == 401


def test_wrong_enter_token_is_refused(stranger: TestClient, guard: StationGuard) -> None:
    for query in ["", "?t=", "?t=zly-token"]:
        assert stranger.get(ENTER_PATH + query, follow_redirects=False).status_code == 403
    # Nieudane próby nie zużywają poprawnego tokenu.
    resp = stranger.get(guard.enter_url().removeprefix(BASE), follow_redirects=False)
    assert resp.status_code == 303


def test_enter_only_by_get(stranger: TestClient, guard: StationGuard) -> None:
    resp = stranger.post(ENTER_PATH, params={"t": guard.enter_token}, headers={"Origin": BASE})
    assert resp.status_code == 403


@pytest.mark.parametrize(
    "host",
    ["evil.example.com", f"evil.example.com:{PORT}", "127.0.0.1", "127.0.0.1:1", "0.0.0.0:54321"],
)
def test_dns_rebinding_host_is_refused(window: TestClient, host: str) -> None:
    """Strona z domeną przepiętą na 127.0.0.1 wysyła własny nagłówek Host; nawet z ciasteczkiem
    (którego przeglądarka by jej nie dała) żądanie jest odrzucane."""
    assert window.get("/api/profiles", headers={"Host": host}).status_code == 400


def test_localhost_host_is_allowed(window: TestClient) -> None:
    assert window.get("/api/profiles", headers={"Host": f"localhost:{PORT}"}).status_code == 200


@pytest.mark.parametrize("origin", ["https://evil.example.com", "null", "http://127.0.0.1:1"])
def test_foreign_origin_cannot_change_data(window: TestClient, origin: str) -> None:
    resp = window.post("/api/text/analyze", json={"text": "x"}, headers={"Origin": origin})
    assert resp.status_code == 403


def test_refusals_carry_security_headers(stranger: TestClient) -> None:
    resp = stranger.get("/api/profiles")
    assert resp.headers["X-Frame-Options"] == "DENY"
    assert resp.headers["Cache-Control"] == "no-store"


def test_tokens_are_random_and_not_in_repr() -> None:
    a, b = StationGuard(port=1), StationGuard(port=1)
    assert a.enter_token != b.enter_token
    assert a.session_secret != a.enter_token
    assert len(a.enter_token) >= 40
    assert a.enter_token not in repr(a) and a.session_secret not in repr(a)


def test_without_guard_station_api_stays_open_for_development(tmp_path: Path) -> None:
    """`anonimizator-server` (praca nad interfejsem) nie ma launchera ani tokenu."""
    settings = Settings(preload_engine=False, update_check=False, data_dir=tmp_path)
    with TestClient(create_app(settings)) as client:
        assert client.get("/api/profiles").status_code == 200

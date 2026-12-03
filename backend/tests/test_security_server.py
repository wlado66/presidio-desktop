"""Tryb serwerowy: dostęp do cudzych plików (IDOR) na każdym endpoincie z identyfikatorem,
sesje (fixation, wylogowanie, skrót tokenu w bazie), ciasteczko Secure przy HTTPS, limit
wysyłanych plików."""

import hashlib
import io
import sqlite3
import time
from pathlib import Path

import openpyxl
import pytest
from fastapi.testclient import TestClient
from test_server_mode import _login, _settings, fake_ldap, server  # noqa: F401 – fixture
from tests_helpers import make_contract

from app.auth import service as auth
from app.auth.service import SESSION_COOKIE
from app.main import create_app

PESEL = "44051401359"


def _wait(client: TestClient, job_id: str) -> dict:  # type: ignore[type-arg]
    for _ in range(1000):
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["status"] in ("done", "error"):
            return job
        time.sleep(0.01)
    raise AssertionError("zadanie nie skończyło się")


def _xlsx_bytes() -> bytes:
    wb = openpyxl.Workbook()
    wb.active.append(["PESEL", "Nazwisko"])
    wb.active.append([PESEL, "Kowalski"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@pytest.fixture
def janek(server, tmp_path: Path):  # type: ignore[no-untyped-def]  # noqa: F811
    """Jan ma dokument po analizie i eksporcie, tabelę oraz wynik wsadowy."""
    jan = _login(server, "jan.kowalski", "Haslo1!")
    profile_id = jan.get("/api/profiles").json()[0]["id"]
    src = make_contract(tmp_path / "umowa.docx")
    doc = jan.post("/api/documents/upload", files={"files": (src.name, src.read_bytes())})
    doc_id = doc.json()[0]["id"]
    job = jan.post(f"/api/documents/{doc_id}/analyze", json={"profile_id": profile_id}).json()
    assert _wait(jan, job["id"])["status"] == "done"
    export = jan.post(f"/api/documents/{doc_id}/export", json={}).json()
    table = jan.post("/api/documents/upload", files={"files": ("dane.xlsx", _xlsx_bytes())})
    table_id = table.json()[0]["id"]
    batch = jan.post("/api/batch", json={"profile_id": profile_id, "item_ids": [doc_id]}).json()
    batch_done = _wait(jan, batch["id"])
    assert batch_done["status"] == "done", batch_done
    return {
        "client": jan,
        "profile_id": profile_id,
        "doc": doc_id,
        "table": table_id,
        "job": job["id"],
        "export_file": export["download_url"].rsplit("/", 1)[1],
        "batch": batch_done["result"]["batch"],
    }


def _foreign_requests(j: dict) -> list[tuple[str, str, dict | None]]:  # type: ignore[type-arg]
    d, t = j["doc"], j["table"]
    detections = {"segment_id": "s0", "detections": []}
    return [
        ("GET", f"/api/documents/{d}", None),
        ("DELETE", f"/api/documents/{d}", None),
        ("POST", f"/api/documents/{d}/analyze", {"profile_id": j["profile_id"]}),
        ("PUT", f"/api/documents/{d}/detections", detections),
        ("PUT", f"/api/documents/{d}/review", {"action": "add", "segments": [detections]}),
        ("GET", f"/api/documents/{d}/pages", None),
        ("GET", f"/api/documents/{d}/pages/0/image", None),
        ("GET", f"/api/documents/{d}/pages/0/preview", None),
        ("PUT", f"/api/documents/{d}/selection", {"included": False}),
        ("POST", f"/api/documents/{d}/export", {}),
        ("GET", f"/api/documents/{d}/exports/{j['export_file']}", None),
        ("GET", f"/api/jobs/{j['job']}", None),
        ("GET", f"/api/batch/{j['batch']}/download", None),
        ("POST", "/api/batch", {"profile_id": j["profile_id"], "item_ids": [d]}),
        ("GET", f"/api/tables/{t}", None),
        ("POST", f"/api/tables/{t}/analyze", {"profile_id": j["profile_id"]}),
        ("PUT", f"/api/tables/{t}/rules", {"rules": []}),
        ("PUT", f"/api/tables/{t}/phrases", {"action": "add", "phrases": []}),
        ("POST", f"/api/tables/{t}/preview", {"rules": []}),
        ("POST", f"/api/tables/{t}/export", {}),
    ]


def test_other_user_cannot_touch_anything_by_id(server, janek) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    """Każdy endpoint z identyfikatorem pliku, zadania lub wyniku wsadowego: dla innego
    użytkownika 404 (bez ujawniania, że zasób istnieje) i żadnych danych w odpowiedzi."""
    anna = _login(server, "anna.nowak", "Haslo2!")
    for method, url, body in _foreign_requests(janek):
        resp = anna.request(method, url, json=body)
        assert resp.status_code == 404, f"{method} {url}: {resp.status_code} {resp.text[:200]}"
        assert PESEL not in resp.text and "Kowalski" not in resp.text, url
    # Jan nadal ma swój plik (DELETE Anny niczego nie usunął).
    jan = janek["client"]
    assert jan.get(f"/api/documents/{janek['doc']}").status_code == 200
    assert jan.get(f"/api/batch/{janek['batch']}/download").status_code == 200


@pytest.mark.parametrize(
    "url",
    [
        "/api/documents/..%2F..%2Fanonimizator.db",
        "/api/documents/x%5C..%5Cx",
        "/api/batch/..%2F..%2Fanonimizator.db/download",
        "/api/batch/wsad-..%2Fx/download",
    ],
)
def test_path_tricks_in_ids_are_refused(server, url: str) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    jan = _login(server, "jan.kowalski", "Haslo1!")
    assert jan.get(url).status_code == 404


def test_export_filename_cannot_escape_export_folder(server, janek) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    jan = janek["client"]
    for name in ["..%2F..%2Fanonimizator.db", "..%2Fstan.json", "..%5Ckopia.docx"]:
        resp = jan.get(f"/api/documents/{janek['doc']}/exports/{name}")
        assert resp.status_code == 404, name


def test_session_token_is_new_on_login_and_dead_after_logout(server) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    client = TestClient(server)
    client.cookies.set(SESSION_COOKIE, "token-podrzucony-przez-atakujacego")
    resp = client.post("/api/auth/login", json={"login": "jan.kowalski", "password": "Haslo1!"})
    token = resp.cookies.get(SESSION_COOKIE)
    assert token and token != "token-podrzucony-przez-atakujacego"
    csrf = resp.json()["csrf"]

    # Wylogowanie unieważnia token po stronie serwera, nie tylko usuwa ciasteczko.
    assert client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf}).status_code == 204
    replay = TestClient(server)
    replay.cookies.set(SESSION_COOKIE, token)
    assert replay.get("/api/profiles").status_code == 401

    # Ponowne logowanie daje inny token i inny token CSRF.
    again = TestClient(server).post(
        "/api/auth/login", json={"login": "jan.kowalski", "password": "Haslo1!"}
    )
    assert again.cookies.get(SESSION_COOKIE) != token
    assert again.json()["csrf"] != csrf


def test_csrf_token_is_bound_to_session(server) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    jan = _login(server, "jan.kowalski", "Haslo1!")
    anna = _login(server, "anna.nowak", "Haslo2!")
    anna.headers["X-CSRF-Token"] = jan.headers["X-CSRF-Token"]
    assert anna.post("/api/auth/logout").status_code == 403


def test_database_stores_only_token_hash(server, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    client = TestClient(server)
    resp = client.post("/api/auth/login", json={"login": "jan.kowalski", "password": "Haslo1!"})
    token = resp.cookies.get(SESSION_COOKIE)
    assert token
    with sqlite3.connect(tmp_path / "anonimizator.db") as db:
        hashes = [row[0] for row in db.execute("SELECT token_hash FROM sessions")]
    assert token not in hashes
    assert hashlib.sha256(token.encode()).hexdigest() in hashes


def test_cookie_secure_with_https(tmp_path: Path, analyzer, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(auth, "ldap_authenticate", fake_ldap)
    cert, key = tmp_path / "cert.pem", tmp_path / "key.pem"
    settings = _settings(tmp_path, allow_http=False, ssl_certfile=cert, ssl_keyfile=key)
    app = create_app(settings)
    with TestClient(app, base_url="https://anonimizator.urzad.local") as client:
        resp = client.post("/api/auth/login", json={"login": "jan.kowalski", "password": "Haslo1!"})
        cookie = resp.headers["set-cookie"].lower()
        assert "secure" in cookie and "httponly" in cookie and "samesite=strict" in cookie
        assert "max-age=31536000" in resp.headers["strict-transport-security"]


def test_upload_size_limit(server) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    server.state.settings.max_upload_mb = 1
    jan = _login(server, "jan.kowalski", "Haslo1!")
    big = b"x" * (1024 * 1024 + 1)
    resp = jan.post("/api/documents/upload", files={"files": ("duzy.txt", big)})
    assert resp.status_code == 413
    assert jan.get("/api/documents").json() == []

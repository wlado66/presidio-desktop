"""Tryb serwerowy: logowanie AD, role, sesje, CSRF, izolacja użytkowników, audyt, HTTPS."""

import time
from pathlib import Path

import ldap3
import pytest
from fastapi.testclient import TestClient
from presidio_anonymizer import AnonymizerEngine

from app.auth import service as auth
from app.core.config import Mode, Settings
from app.engines.presidio_engine import EngineState
from app.main import ServerConfigError, check_server_settings, create_app

PESEL = "44051401359"

# Konta „w AD” do testów: login → (hasło, nazwa, grupy)
DIRECTORY = {
    "jan.kowalski": ("Haslo1!", "Jan Kowalski", ["Presidio-Users"]),
    "anna.nowak": ("Haslo2!", "Anna Nowak", ["Presidio-Users", "Presidio-Deanonymize"]),
    "admin.it": ("Haslo3!", "Admin IT", ["Presidio-Admins"]),
    "obcy": ("Haslo4!", "Ktoś Obcy", ["Wydzial-Finansow"]),
}


def fake_ldap(login: str, password: str, settings: Settings) -> auth.User:
    entry = DIRECTORY.get(login)
    if entry is None or entry[0] != password:
        raise auth.AuthError("Nieprawidłowy login lub hasło.")
    return auth.User(login, entry[1], auth.roles_from_groups(entry[2], settings))


def _settings(tmp_path: Path, **kw: object) -> Settings:
    base: dict[str, object] = {
        "preload_engine": False,
        "frontend_dist": tmp_path / "x",
        "data_dir": tmp_path,
        "mode": Mode.SERVER,
        "allow_http": True,
        "ldap_url": "ldaps://dc.test",
        "ldap_domain": "urzad.test",
        "ldap_base_dn": "DC=urzad,DC=test",
    }
    base.update(kw)
    return Settings(**base)  # type: ignore[arg-type]


@pytest.fixture
def server(tmp_path, analyzer, monkeypatch):  # type: ignore[no-untyped-def]
    monkeypatch.setattr(auth, "ldap_authenticate", fake_ldap)
    app = create_app(_settings(tmp_path))
    engines = app.state.engines
    engines._build = lambda: (analyzer, AnonymizerEngine(), ["pl", "en"])
    with TestClient(app):
        engines.start_background()
        while engines.status().state == EngineState.LOADING:
            time.sleep(0.01)
        yield app


def _login(app, login: str, password: str) -> TestClient:  # type: ignore[no-untyped-def]
    client = TestClient(app)
    resp = client.post("/api/auth/login", json={"login": login, "password": password})
    assert resp.status_code == 200, resp.text
    client.headers["X-CSRF-Token"] = resp.json()["csrf"]
    return client


def test_api_requires_login(server) -> None:  # type: ignore[no-untyped-def]
    anon = TestClient(server)
    assert anon.get("/api/health").status_code == 200
    assert anon.get("/api/profiles").status_code == 401
    assert anon.get("/api/documents").status_code == 401
    me = anon.get("/api/auth/me").json()
    assert me["authenticated"] is False and me["mode"] == "server"


def test_login_sets_httponly_cookie_and_roles(server) -> None:  # type: ignore[no-untyped-def]
    client = TestClient(server)
    resp = client.post(
        "/api/auth/login", json={"login": "URZAD\\Jan.Kowalski", "password": "Haslo1!"}
    )
    assert resp.status_code == 200
    cookie = resp.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=strict" in cookie
    body = resp.json()
    assert body["login"] == "jan.kowalski" and body["display_name"] == "Jan Kowalski"
    assert body["permissions"] == ["anonymize"]
    assert client.get("/api/profiles").status_code == 200


def test_wrong_password_and_missing_group(server) -> None:  # type: ignore[no-untyped-def]
    client = TestClient(server)
    bad = client.post("/api/auth/login", json={"login": "jan.kowalski", "password": "zle"})
    assert bad.status_code == 401
    other = client.post("/api/auth/login", json={"login": "obcy", "password": "Haslo4!"})
    assert other.status_code == 403 and "Presidio-Users" in other.json()["detail"]
    empty = client.post("/api/auth/login", json={"login": "jan.kowalski", "password": " "})
    assert empty.status_code == 401


def test_login_throttled_after_failures(server) -> None:  # type: ignore[no-untyped-def]
    client = TestClient(server)
    for _ in range(5):
        client.post("/api/auth/login", json={"login": "jan.kowalski", "password": "zle"})
    resp = client.post("/api/auth/login", json={"login": "jan.kowalski", "password": "Haslo1!"})
    assert resp.status_code == 429


def test_csrf_required_for_changes(server) -> None:  # type: ignore[no-untyped-def]
    client = _login(server, "jan.kowalski", "Haslo1!")
    token = client.headers.pop("X-CSRF-Token")
    resp = client.put("/api/preferences/note", json={"udip": True, "person": "X"})
    assert resp.status_code == 403
    client.headers["X-CSRF-Token"] = token
    assert (
        client.put("/api/preferences/note", json={"udip": True, "person": "X"}).status_code == 200
    )


def test_note_person_defaults_to_ad_name(server) -> None:  # type: ignore[no-untyped-def]
    client = _login(server, "anna.nowak", "Haslo2!")
    assert client.get("/api/preferences/note").json()["person"] == "Anna Nowak"


def test_logout_ends_session(server) -> None:  # type: ignore[no-untyped-def]
    client = _login(server, "jan.kowalski", "Haslo1!")
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/profiles").status_code == 401


def test_users_see_only_their_files(server, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    jan = _login(server, "jan.kowalski", "Haslo1!")
    anna = _login(server, "anna.nowak", "Haslo2!")
    resp = jan.post(
        "/api/documents/upload", files={"files": ("jan.txt", f"PESEL {PESEL}".encode())}
    )
    assert resp.status_code == 201, resp.text
    item_id = resp.json()[0]["id"]
    assert [i["id"] for i in jan.get("/api/documents").json()] == [item_id]
    assert anna.get("/api/documents").json() == []
    assert anna.get(f"/api/documents/{item_id}").status_code == 404
    assert anna.delete(f"/api/documents/{item_id}").status_code == 404


def test_station_only_paths_forbidden(server, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    jan = _login(server, "jan.kowalski", "Haslo1!")
    src = tmp_path / "a.txt"
    src.write_text("x", encoding="utf-8")
    assert jan.post("/api/documents/open-path", json={"path": str(src)}).status_code == 403


def test_roles_admin_and_deanonymize(server) -> None:  # type: ignore[no-untyped-def]
    jan = _login(server, "jan.kowalski", "Haslo1!")
    anna = _login(server, "anna.nowak", "Haslo2!")
    admin = _login(server, "admin.it", "Haslo3!")
    body = {"text": "x", "key": "WmZq4t7w!z%C&F)J"}
    assert jan.post("/api/deanonymize", json=body).status_code == 403
    assert anna.post("/api/deanonymize", json=body).status_code == 200
    assert admin.post("/api/deanonymize", json=body).status_code == 403  # osobna grupa

    profile = jan.get("/api/profiles").json()[0]
    data = {k: v for k, v in profile.items() if k not in ("id", "builtin")} | {"name": "Nowy"}
    assert jan.post("/api/profiles", json=data).status_code == 403
    assert admin.post("/api/profiles", json=data).status_code == 201
    assert jan.get("/api/audit").status_code == 403
    assert admin.get("/api/audit").status_code == 200


def test_audit_records_operations_without_values(server) -> None:  # type: ignore[no-untyped-def]
    jan = _login(server, "jan.kowalski", "Haslo1!")
    TestClient(server).post("/api/auth/login", json={"login": "jan.kowalski", "password": "zle"})
    profile_id = jan.get("/api/profiles").json()[0]["id"]
    text = f"PESEL {PESEL}"
    detections = jan.post(
        "/api/text/analyze", json={"text": text, "profile_id": profile_id}
    ).json()["detections"]
    resp = jan.post(
        "/api/text/anonymize",
        json={"text": text, "profile_id": profile_id, "detections": detections},
    )
    assert resp.status_code == 200

    admin = _login(server, "admin.it", "Haslo3!")
    log = admin.get("/api/audit").json()
    ops = [(e["user"], e["operation"], e["success"]) for e in log["entries"]]
    assert ("jan.kowalski", "anonymize_text", True) in ops
    assert ("jan.kowalski", "login", False) in ops
    anon = next(e for e in log["entries"] if e["operation"] == "anonymize_text")
    assert anon["counts"] == {"PL_PESEL": 1}
    assert PESEL not in str(log)
    stats = admin.get("/api/audit/stats").json()
    assert stats["entities"]["PL_PESEL"] == 1 and stats["users"]["jan.kowalski"] >= 2
    only_jan = admin.get("/api/audit", params={"user": "admin.it"}).json()
    assert {e["user"] for e in only_jan["entries"]} == {"admin.it"}


def test_security_headers(server) -> None:  # type: ignore[no-untyped-def]
    resp = TestClient(server).get("/api/health")
    assert resp.headers["X-Frame-Options"] == "DENY"
    assert "frame-ancestors 'none'" in resp.headers["Content-Security-Policy"]
    assert resp.headers["Cache-Control"] == "no-store"


def test_local_admin_account(tmp_path: Path, analyzer, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    def no_ad(*_a: object) -> auth.User:
        raise auth.AuthError("brak AD", 503)

    monkeypatch.setattr(auth, "ldap_authenticate", no_ad)
    app = create_app(_settings(tmp_path, local_admin_hash=auth.hash_password("Awaryjne-123!")))
    with TestClient(app):
        client = TestClient(app)
        ok = client.post(
            "/api/auth/login", json={"login": "admin-awaryjny", "password": "Awaryjne-123!"}
        )
        assert ok.status_code == 200 and "admin" in ok.json()["permissions"]
        bad = client.post("/api/auth/login", json={"login": "admin-awaryjny", "password": "x"})
        assert bad.status_code == 401
        # Inne konta idą do AD (tu niedostępnego): czytelny błąd 503.
        ad = client.post("/api/auth/login", json={"login": "jan", "password": "x"})
        assert ad.status_code == 503


def test_session_expires(server, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    client = _login(server, "jan.kowalski", "Haslo1!")
    server.state.settings.session_hours = 0
    assert client.get("/api/profiles").status_code == 401


def test_server_settings_validation(tmp_path: Path) -> None:
    with pytest.raises(ServerConfigError, match="HTTPS"):
        check_server_settings(_settings(tmp_path, allow_http=False))
    with pytest.raises(ServerConfigError, match="logowania"):
        check_server_settings(_settings(tmp_path, ldap_url=None))
    cert = tmp_path / "c.pem"
    cert.write_text("x")
    ok = _settings(tmp_path, allow_http=False, ssl_certfile=cert, ssl_keyfile=cert)
    check_server_settings(ok)
    check_server_settings(Settings(data_dir=tmp_path))  # stanowisko: tylko 127.0.0.1
    with pytest.raises(ServerConfigError, match="127.0.0.1"):
        check_server_settings(Settings(data_dir=tmp_path, host="0.0.0.0"))  # noqa: S104


def test_spa_fallback(tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html>app</html>")
    app = create_app(Settings(preload_engine=False, frontend_dist=dist, data_dir=tmp_path))
    with TestClient(app) as client:
        assert client.get("/tabele").text == "<html>app</html>"
        assert client.get("/brak.js").status_code == 404
        assert client.get("/api/brak").status_code == 404


def test_login_normalization_and_roles() -> None:
    assert auth.normalize_login("URZAD\\Jan.Kowalski") == "jan.kowalski"
    assert auth.normalize_login("jan.kowalski@urzad.local") == "jan.kowalski"
    s = Settings(group_users="Presidio-Users", group_admins="IT-Admini")
    assert auth.roles_from_groups(["presidio-users", "IT-ADMINI"], s) == ["user", "admin"]


def test_directory_lookup_with_mock_ldap() -> None:
    server = ldap3.Server("fake")
    conn = ldap3.Connection(server, user="cn=svc", password="x", client_strategy=ldap3.MOCK_SYNC)
    conn.strategy.add_entry(
        "CN=Jan Kowalski,OU=Pracownicy,DC=urzad,DC=test",
        {
            "objectClass": ["user"],
            "sAMAccountName": "jan.kowalski",
            "displayName": "Jan Kowalski",
            "memberOf": ["CN=Presidio-Users,OU=Grupy,DC=urzad,DC=test"],
        },
    )
    conn.strategy.add_entry("cn=svc", {"userPassword": "x", "objectClass": ["user"]})
    conn.bind()
    display, groups = auth.directory_lookup(conn, "jan.kowalski", "DC=urzad,DC=test")
    assert display == "Jan Kowalski"
    assert "Presidio-Users" in groups
    with pytest.raises(auth.AuthError):
        auth.directory_lookup(conn, "nie.ma", "DC=urzad,DC=test")


def test_hash_cli_and_config_file(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from argon2 import PasswordHasher

    from app.auth import hash_cli
    from app.core import config

    src, out = tmp_path / "p.txt", tmp_path / "h.txt"
    src.write_text("krotkie\n", encoding="utf-8")
    assert hash_cli.main([str(src), str(out)]) == 1
    src.write_text("Dlugie-haslo-123\n", encoding="utf-8")
    assert hash_cli.main([str(src), str(out)]) == 0
    assert PasswordHasher().verify(out.read_text(encoding="utf-8"), "Dlugie-haslo-123")

    cfg = tmp_path / "anonimizator.env"
    cfg.write_text("ANONIMIZATOR_MODE=server\nANONIMIZATOR_PORT=8443\n", encoding="utf-8")
    monkeypatch.setenv("ANONIMIZATOR_CONFIG", str(cfg))
    assert config.config_files()[0] == cfg
    s = Settings(_env_file=config.config_files())  # type: ignore[call-arg]
    assert s.mode == Mode.SERVER and s.port == 8443


def test_recognizers_admin_only(server) -> None:  # type: ignore[no-untyped-def]
    """Ustawienia rozpoznawaczy dotyczą wszystkich: zmienia je tylko administrator."""
    jan = _login(server, "jan.kowalski", "Haslo1!")
    admin = _login(server, "admin.it", "Haslo3!")
    body = {
        "name": "Sygnatura",
        "entity_type": "NR_SPRAWY",
        "patterns": [{"name": "znak", "regex": r"\bSO\.\d{4}\b", "score": 0.5}],
    }
    assert jan.get("/api/recognizers").status_code == 200
    test = jan.post("/api/recognizers/test", json={"recognizer": body, "text": "SO.1234"})
    assert test.status_code == 200 and len(test.json()["detections"]) == 1
    assert jan.post("/api/recognizers/custom", json=body).status_code == 403
    off = {"enabled": False}
    assert jan.put("/api/recognizers/builtin/PlPeselRecognizer", json=off).status_code == 403
    assert admin.post("/api/recognizers/custom", json=body).status_code == 201
    assert admin.put("/api/recognizers/builtin/PlPeselRecognizer", json=off).status_code == 200

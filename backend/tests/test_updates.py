"""Aktualizacje z GitHub Releases: wersje, praca offline, suma SHA-256, uprawnienia, launcher."""

import hashlib
import io
import json
import re
import tomllib
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import pytest
from desktop.launcher import DesktopApi
from fastapi.testclient import TestClient
from test_server_mode import _settings as server_settings
from test_server_mode import fake_ldap

from app import __version__
from app.auth import service as auth
from app.core.config import Settings
from app.main import create_app
from app.updates import service as upd
from app.updates.service import Updater, is_newer, parse_checksum, parse_version

ROOT = Path(__file__).resolve().parents[2]
REPO = "wlado66/presidio-desktop"
INSTALLER = b"MZ" + b"\x00" * 4096 + b"instalator testowy"


# --- atrapa GitHuba -------------------------------------------------------------------
class FakeResponse(io.BytesIO):
    def __init__(self, data: bytes, url: str) -> None:
        super().__init__(data)
        self._url = url
        self.headers = {"Content-Length": str(len(data))}

    def geturl(self) -> str:
        return self._url


def release_json(version: str = "9.9.9", *, checksum: bool = True, **extra: Any) -> bytes:
    name = f"Anonimizator-{version}-instalator.exe"
    assets = [
        {
            "name": name,
            "size": len(INSTALLER),
            "browser_download_url": f"https://github.com/{REPO}/releases/download/v{version}/{name}",
        }
    ]
    if checksum:
        assets.append(
            {
                "name": name + ".sha256",
                "size": 100,
                "browser_download_url": (
                    f"https://github.com/{REPO}/releases/download/v{version}/{name}.sha256"
                ),
            }
        )
    data = {
        "tag_name": f"v{version}",
        "name": f"Wersja {version}",
        "body": "## Zmiany\n- Szybsze OCR",
        "html_url": f"https://github.com/{REPO}/releases/tag/v{version}",
        "published_at": "2026-12-01T10:00:00Z",
        "draft": False,
        "prerelease": False,
        "assets": assets,
    }
    data.update(extra)
    return json.dumps(data).encode()


class FakeGitHub:
    """Odpowiada na adresy jak GitHub; zapisuje wszystkie żądania."""

    def __init__(self, release: bytes | None = None, checksum: str | None = None) -> None:
        self.release = release if release is not None else release_json()
        self.checksum = checksum
        self.installer = INSTALLER
        self.requests: list[urllib.request.Request] = []
        self.redirect_to: str | None = None

    def __call__(self, request: urllib.request.Request, timeout: float) -> FakeResponse:
        self.requests.append(request)
        url = request.full_url
        if url.endswith("/releases/latest"):
            return FakeResponse(self.release, url)
        if url.endswith(".sha256"):
            digest = self.checksum or hashlib.sha256(self.installer).hexdigest()
            name = url.rsplit("/", 1)[1].removesuffix(".sha256")
            return FakeResponse(f"{digest}  {name}\n".encode(), url)
        if url.endswith(".exe"):
            final = self.redirect_to or url.replace(
                "https://github.com/", "https://release-assets.githubusercontent.com/"
            )
            return FakeResponse(self.installer, final)
        raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)  # type: ignore[arg-type]


def make_updater(tmp_path: Path, opener: Any, current: str = "1.0.0", **kw: Any) -> Updater:
    return Updater(
        repo=REPO,
        api_url="https://api.github.com",
        current_version=current,
        download_dir=tmp_path / "aktualizacje",
        policy_enabled=kw.pop("policy_enabled", True),
        opener=opener,
    )


# --- wersje ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("candidate", "current", "newer"),
    [
        ("1.0.1", "1.0.0", True),
        ("v1.1.0", "1.0.9", True),
        ("2.0.0", "1.99.99", True),
        ("1.10.0", "1.9.0", True),  # liczbowo, nie tekstowo
        ("1.0.0", "1.0.0", False),
        ("0.9.9", "1.0.0", False),
        ("1.0.0", "1.0.0-rc.1", True),  # wydanie nowsze od wersji przedpremierowej
        ("1.0.0-rc.2", "1.0.0-rc.1", True),
        ("1.0.0-rc.10", "1.0.0-rc.9", True),
        ("1.0.0-beta", "1.0.0", False),
        ("1.0.0+build.5", "1.0.0", False),  # metadane kompilacji nie zmieniają wersji
        ("nie-wersja", "1.0.0", False),
        ("1.0", "0.1.0", False),
    ],
)
def test_version_comparison(candidate: str, current: str, newer: bool) -> None:
    assert is_newer(candidate, current) is newer


def test_parse_version_rejects_garbage() -> None:
    with pytest.raises(ValueError):
        parse_version("1.2.x")


def test_app_version_matches_pyproject() -> None:
    """Workflow wydania porównuje tag z pyproject.toml; aplikacja musi mieć tę samą wersję."""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["project"]["version"] == __version__
    parse_version(__version__)


def test_versions_consistent_across_repository() -> None:
    """Ta sama wersja w frontendzie i uv.lock, wpis w CHANGELOG.md (z niego opis wydania)."""
    package = json.loads((ROOT / "frontend" / "package.json").read_text(encoding="utf-8"))
    assert package["version"] == __version__
    lock = json.loads((ROOT / "frontend" / "package-lock.json").read_text(encoding="utf-8"))
    assert lock["version"] == __version__
    assert lock["packages"][""]["version"] == __version__
    uv_lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    own = [p for p in uv_lock["package"] if p["name"] == "anonimizator"]
    assert own and own[0]["version"] == __version__
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert re.search(rf"^## \[{re.escape(__version__)}\]", changelog, re.MULTILINE)


def test_parse_checksum_formats() -> None:
    digest = "a" * 64
    assert parse_checksum(f"{digest}  plik.exe\n", "plik.exe") == digest
    assert parse_checksum(f"{digest.upper()} *plik.exe", "plik.exe") == digest
    assert parse_checksum(digest, "plik.exe") == digest
    with pytest.raises(upd.UpdateError):
        parse_checksum(f"{digest}  inny.exe", "plik.exe")
    with pytest.raises(upd.UpdateError):
        parse_checksum("brak sumy", "plik.exe")


# --- sprawdzanie ----------------------------------------------------------------------
def test_newer_release_is_available_and_only_version_query_is_sent(tmp_path: Path) -> None:
    github = FakeGitHub()
    status = make_updater(tmp_path, github).check()
    assert status.status == "available"
    assert status.release is not None and status.release.version == "9.9.9"
    assert "Szybsze OCR" in status.release.notes
    assert len(github.requests) == 1
    request = github.requests[0]
    assert request.full_url == f"https://api.github.com/repos/{REPO}/releases/latest"
    assert request.get_method() == "GET" and request.data is None
    # tylko stałe nagłówki: bez tokenu, ciasteczek i danych o użytkowniku
    assert {h[0].lower() for h in request.header_items()} <= {
        "accept",
        "user-agent",
        "x-github-api-version",
    }
    assert request.get_header("User-agent") == upd.USER_AGENT


def test_same_or_older_release_is_up_to_date(tmp_path: Path) -> None:
    for version in ("1.0.0", "0.5.0"):
        status = make_updater(tmp_path, FakeGitHub(release_json(version))).check()
        assert status.status == "up_to_date" and status.release is None


@pytest.mark.parametrize(
    "release",
    [
        release_json(prerelease=True),
        release_json(draft=True),
        release_json(tag_name="najnowsza"),
        release_json(assets=[]),
        b"{nie json",
        b"[]",
    ],
)
def test_odd_releases_are_ignored(tmp_path: Path, release: bytes) -> None:
    status = make_updater(tmp_path, FakeGitHub(release)).check()
    assert status.status in ("up_to_date", "idle")
    assert status.error is None and status.release is None


def test_no_network_is_silently_skipped(tmp_path: Path) -> None:
    """Domyślne połączenie przez urllib przy zablokowanej sieci (autouse block_network)."""
    updater = Updater(
        repo=REPO,
        api_url="https://api.github.com",
        current_version="1.0.0",
        download_dir=tmp_path,
        policy_enabled=True,
    )
    status = updater.check()
    assert status.status == "idle" and status.error is None and status.last_check_failed


@pytest.mark.parametrize(
    "error",
    [
        urllib.error.URLError("brak sieci"),
        TimeoutError("timeout"),
        urllib.error.HTTPError("x", 403, "rate limit", {}, None),  # type: ignore[arg-type]
        ConnectionResetError(),
    ],
)
def test_github_errors_are_silent(tmp_path: Path, error: Exception) -> None:
    def failing(request: urllib.request.Request, timeout: float) -> FakeResponse:
        raise error

    status = make_updater(tmp_path, failing).check()
    assert status.status == "idle" and status.error is None and status.last_check_failed


def test_disabled_updater_does_not_touch_network(tmp_path: Path) -> None:
    github = FakeGitHub()
    updater = make_updater(tmp_path, github, policy_enabled=False)
    assert updater.check().status == "disabled"
    assert updater.check_in_background() is None
    updater = make_updater(tmp_path, github)
    updater.user_enabled = False
    assert updater.check().status == "disabled"
    assert github.requests == []


# --- pobieranie i suma kontrolna ---------------------------------------------------------
def test_download_verifies_checksum(tmp_path: Path) -> None:
    updater = make_updater(tmp_path, FakeGitHub())
    updater.check()
    status = updater.download()
    assert status.status == "ready", status.error
    path = updater.verified_installer()
    assert path is not None and path.read_bytes() == INSTALLER
    assert status.downloaded == len(INSTALLER)
    assert not list(path.parent.glob("*.part"))


def test_wrong_checksum_aborts_and_removes_file(tmp_path: Path) -> None:
    updater = make_updater(tmp_path, FakeGitHub(checksum="0" * 64))
    updater.check()
    status = updater.download()
    assert status.status == "error"
    assert status.error is not None and "SHA-256" in status.error
    assert updater.verified_installer() is None
    assert not any((tmp_path / "aktualizacje").iterdir())  # ani .exe, ani .part


def test_missing_checksum_file_aborts(tmp_path: Path) -> None:
    updater = make_updater(tmp_path, FakeGitHub(release_json(checksum=False)))
    updater.check()
    status = updater.download()
    assert status.status == "error" and ".sha256" in (status.error or "")
    assert updater.verified_installer() is None


def test_download_network_error_is_reported(tmp_path: Path) -> None:
    github = FakeGitHub()
    updater = make_updater(tmp_path, github)
    updater.check()
    github.installer = b""

    def broken(request: urllib.request.Request, timeout: float) -> FakeResponse:
        if request.full_url.endswith(".exe"):
            raise urllib.error.URLError("zerwane połączenie")
        return github(request, timeout)

    updater._open = broken
    status = updater.download()
    assert status.status == "error" and "połączenie" in (status.error or "")
    # można spróbować ponownie
    updater._open = FakeGitHub()
    assert updater.download().status == "ready"


def test_redirect_outside_github_is_rejected(tmp_path: Path) -> None:
    github = FakeGitHub()
    github.redirect_to = "https://example.com/zly.exe"
    updater = make_updater(tmp_path, github)
    updater.check()
    status = updater.download()
    assert status.status == "error" and "adres" in (status.error or "")


def test_tampered_installer_is_not_started(tmp_path: Path) -> None:
    updater = make_updater(tmp_path, FakeGitHub())
    updater.check()
    updater.download()
    path = updater.verified_installer()
    assert path is not None
    path.write_bytes(INSTALLER + b"zmiana")
    assert updater.verified_installer() is None
    assert updater.status().status == "error"


# --- launcher (stanowisko): instalator po zamknięciu aplikacji -------------------------------
class FakeWindow:
    destroyed = False

    def destroy(self) -> None:
        self.destroyed = True


def test_desktop_install_runs_verified_installer_after_close(tmp_path: Path) -> None:
    updater = make_updater(tmp_path, FakeGitHub())
    api = DesktopApi(updater)
    window = FakeWindow()
    api._attach_window(window)
    assert api.install_update() is False  # nic nie pobrano
    updater.check()
    updater.download()
    assert api.install_update() is True
    assert window.destroyed
    started: list[str] = []
    assert api.run_pending_installer(started.append) is True
    assert started == [str(updater.verified_installer())]


def test_desktop_install_refuses_tampered_file(tmp_path: Path) -> None:
    updater = make_updater(tmp_path, FakeGitHub())
    updater.check()
    updater.download()
    api = DesktopApi(updater)
    window = FakeWindow()
    api._attach_window(window)
    assert api.install_update()
    path = updater.verified_installer()
    assert path is not None
    path.write_bytes(b"podmieniony")
    started: list[str] = []
    assert api.run_pending_installer(started.append) is False and started == []


# --- API --------------------------------------------------------------------------------
def _station(tmp_path: Path, **kw: Any) -> TestClient:
    settings = Settings(preload_engine=False, frontend_dist=tmp_path / "x", data_dir=tmp_path, **kw)
    return TestClient(create_app(settings))


def test_api_station_check_download_and_setting(tmp_path: Path) -> None:
    with _station(tmp_path, update_check=True) as client:
        client.app.state.updater._open = FakeGitHub()  # type: ignore[attr-defined]
        status = client.post("/api/updates/check").json()
        assert status["status"] == "available" and status["release"]["version"] == "9.9.9"
        assert status["current_version"] == __version__
        resp = client.post("/api/updates/download")
        assert resp.status_code == 200
        for _ in range(500):
            status = client.get("/api/updates").json()
            if status["status"] in ("ready", "error"):
                break
        assert status["status"] == "ready" and status["installer_path"]
        # wyłączenie zapamiętane w bazie, po restarcie nadal wyłączone
        assert (
            client.put("/api/updates/settings", json={"enabled": False}).json()["enabled"] is False
        )
    with _station(tmp_path, update_check=True) as client:
        status = client.get("/api/updates").json()
        assert status["enabled"] is False and status["status"] == "disabled"


def test_api_policy_disabled_cannot_be_enabled(tmp_path: Path) -> None:
    with _station(tmp_path, update_check=False) as client:
        status = client.get("/api/updates").json()
        assert status["policy_disabled"] is True and status["enabled"] is False
        resp = client.put("/api/updates/settings", json={"enabled": True})
        assert resp.status_code == 409


def test_api_startup_offline_does_not_fail(tmp_path: Path) -> None:
    """Start z włączonym sprawdzaniem bez internetu: aplikacja działa, bez błędu."""
    with _station(tmp_path, update_check=True) as client:
        assert client.get("/api/health").status_code == 200
        for _ in range(200):
            status = client.get("/api/updates").json()
            if status["status"] != "checking":
                break
        assert status["status"] == "idle" and status["error"] is None


def test_api_server_only_admins_see_updates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(auth, "ldap_authenticate", fake_ldap)
    app = create_app(server_settings(tmp_path, update_check=False))
    with TestClient(app) as user:
        user.post("/api/auth/login", json={"login": "jan.kowalski", "password": "Haslo1!"})
        assert user.get("/api/updates").status_code == 403
    with TestClient(app) as admin:
        admin.post("/api/auth/login", json={"login": "admin.it", "password": "Haslo3!"})
        assert admin.get("/api/updates").status_code == 200
    with TestClient(app) as anonymous:
        assert anonymous.get("/api/updates").status_code == 401


# --- instalator: dane użytkownika zostają po aktualizacji --------------------------------------
def _iss() -> str:
    return (ROOT / "installer" / "anonimizator.iss").read_text(encoding="utf-8-sig")


def test_installer_never_deletes_user_data() -> None:
    """Dane (baza z profilami, przypisami, ustawieniami i dziennikiem, klucze, pliki robocze)
    są w %LOCALAPPDATA%\\Anonimizator albo %ProgramData%\\Anonimizator. Instalator ani
    deinstalator ich nie usuwa; usuwa wyłącznie pliki we własnym katalogu {app}."""
    iss = _iss()
    for section in ("InstallDelete", "UninstallDelete"):
        match = re.search(rf"^\[{section}\]\n(.*?)(?=^\[|\Z)", iss, re.M | re.S)
        if match:
            for line in match.group(1).splitlines():
                if line.strip() and not line.startswith(";"):
                    assert '"{app}\\' in line, line
    code = iss.split("[Code]", 1)[1]
    assert "DelTree" not in code and "DeleteFile(ExpandConstant('{commonappdata}" not in code
    assert "{localappdata}" not in iss.lower()  # instalator w ogóle nie dotyka danych stanowiska


def test_installer_upgrade_keeps_existing_config() -> None:
    """Aktualizacja nie nadpisuje anonimizator.env (stanowisko i serwer)."""
    code = _iss().split("[Code]", 1)[1]
    assert "IsUpgrade" in code
    post_install = code[code.index("procedure CurStepChanged") :]
    assert "if IsUpgrade then" in post_install and "UpdateConfig" in post_install
    assert "UPDATECHECK" in code  # parametr instalacji cichej (Intune/GPO)

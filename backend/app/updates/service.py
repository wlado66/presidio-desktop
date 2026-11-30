"""Aktualizacje z GitHub Releases: sprawdzenie wersji, pobranie instalatora, kontrola SHA-256.

To jedyne połączenie z internetem w czasie działania aplikacji (decyzja właściciela
29.11.2026). Wysyłamy wyłącznie zapytanie GET o najnowsze wydanie publicznego repozytorium
(bez tokenu, bez danych o użytkowniku i dokumentach; nagłówek User-Agent jest stały,
bo GitHub go wymaga) oraz, na żądanie administratora, pobieramy pliki tego wydania.

Brak internetu albo błąd GitHuba przy sprawdzaniu nie jest błędem: sprawdzenie jest po
cichu pomijane. Błąd pobrania (np. niezgodna suma SHA-256) jest pokazywany, bo pobranie
uruchamia użytkownik.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import IO, Literal
from urllib.parse import urlparse

from pydantic import BaseModel

log = logging.getLogger(__name__)

CHECK_TIMEOUT = 5.0
DOWNLOAD_TIMEOUT = 30.0
MAX_RELEASE_JSON = 2 * 1024 * 1024
MAX_CHECKSUM_FILE = 4096
MAX_INSTALLER = 3 * 1024 * 1024 * 1024
MAX_NOTES = 20_000
CHUNK = 1024 * 1024
USER_AGENT = "presidio-desktop-updater"
INSTALLER_RE = re.compile(r"^Anonimizator-(\d+\.\d+\.\d+)-instalator\.exe$")
CHECKSUM_SUFFIX = ".sha256"
ALLOWED_HOSTS = {"api.github.com", "github.com"}
ALLOWED_HOST_SUFFIX = ".githubusercontent.com"  # pliki wydań (przekierowanie z github.com)

_SEMVER = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$")
_SHA256 = re.compile(r"^[0-9a-fA-F]{64}$")

Opener = Callable[[urllib.request.Request, float], IO[bytes]]
Status = Literal[
    "disabled", "idle", "checking", "up_to_date", "available", "downloading", "ready", "error"
]


class UpdateError(Exception):
    """Błąd pokazywany użytkownikowi (po polsku)."""


# --- wersje -------------------------------------------------------------------------
def parse_version(text: str) -> tuple[int, int, int, int, tuple[tuple[int, int | str], ...]]:
    """Klucz porównania wersji semver („1.2.3”, „v1.2.3”, „1.2.3-rc.1”).

    Wersja przedpremierowa jest starsza od wydania o tym samym numerze; części
    przedpremierowe porównujemy wg semver (liczby przed tekstem).
    """
    match = _SEMVER.match(text.strip())
    if not match:
        raise ValueError(f"Niepoprawna wersja: {text!r}")
    major, minor, patch, pre = match.groups()
    parts: tuple[tuple[int, int | str], ...] = ()
    if pre:
        parts = tuple((0, int(p)) if p.isdigit() else (1, p) for p in pre.split("."))
    return int(major), int(minor), int(patch), 0 if pre else 1, parts


def is_newer(candidate: str, current: str) -> bool:
    try:
        return parse_version(candidate) > parse_version(current)
    except ValueError:
        return False


def parse_checksum(text: str, filename: str) -> str:
    """Suma z pliku .sha256 („<sha256>  <nazwa>”, „<sha256> *<nazwa>” albo sama suma)."""
    for line in text.splitlines():
        parts = line.strip().split(maxsplit=1)
        if not parts or not _SHA256.match(parts[0]):
            continue
        name = parts[1].lstrip("*").strip() if len(parts) > 1 else filename
        if name != filename:
            raise UpdateError("Plik .sha256 dotyczy innego pliku niż instalator.")
        return parts[0].lower()
    raise UpdateError("Plik .sha256 nie zawiera sumy kontrolnej.")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


# --- modele -------------------------------------------------------------------------
class ReleaseInfo(BaseModel):
    version: str
    notes: str
    published_at: str | None
    page_url: str
    installer_name: str
    installer_size: int
    installer_url: str
    checksum_url: str | None


class UpdateStatus(BaseModel):
    current_version: str
    enabled: bool  # sprawdzanie włączone (polityka i ustawienie)
    policy_disabled: bool  # wyłączone w konfiguracji instalacji (Intune/GPO)
    status: Status
    release: ReleaseInfo | None = None
    downloaded: int = 0
    total: int = 0
    error: str | None = None
    installer_path: str | None = None  # zweryfikowany instalator (po pobraniu)
    checked_at: datetime | None = None
    last_check_failed: bool = False  # ostatnie sprawdzenie pominięte (brak sieci, błąd GitHub)


def _default_open(request: urllib.request.Request, timeout: float) -> IO[bytes]:
    return urllib.request.urlopen(request, timeout=timeout)  # type: ignore[no-any-return]  # noqa: S310


def _check_url(url: str) -> None:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not (
        host in ALLOWED_HOSTS or host.endswith(ALLOWED_HOST_SUFFIX)
    ):
        raise UpdateError("Nieoczekiwany adres pliku aktualizacji.")


# --- usługa -------------------------------------------------------------------------
class Updater:
    def __init__(
        self,
        *,
        repo: str,
        api_url: str,
        current_version: str,
        download_dir: Path,
        policy_enabled: bool,
        opener: Opener = _default_open,
    ) -> None:
        self.repo = repo
        self.api_url = api_url.rstrip("/")
        self.current_version = current_version
        self.download_dir = download_dir
        self.policy_enabled = policy_enabled
        self.user_enabled = True
        self._open = opener
        self._lock = threading.Lock()
        self._status: Status = "idle"
        self._release: ReleaseInfo | None = None
        self._downloaded = 0
        self._total = 0
        self._error: str | None = None
        self._checked_at: datetime | None = None
        self._check_failed = False
        self._verified: tuple[Path, str] | None = None

    @property
    def enabled(self) -> bool:
        return self.policy_enabled and self.user_enabled

    def status(self) -> UpdateStatus:
        with self._lock:
            status: Status = self._status
            if not self.enabled and status in ("idle", "checking", "up_to_date", "available"):
                status = "disabled"
            return UpdateStatus(
                current_version=self.current_version,
                enabled=self.enabled,
                policy_disabled=not self.policy_enabled,
                status=status,
                release=self._release if status != "disabled" else None,
                downloaded=self._downloaded,
                total=self._total,
                error=self._error,
                installer_path=str(self._verified[0]) if self._verified else None,
                checked_at=self._checked_at,
                last_check_failed=self._check_failed,
            )

    # --- HTTP ------------------------------------------------------------------------
    def _request(self, url: str, timeout: float) -> IO[bytes]:
        _check_url(url)
        request = urllib.request.Request(  # noqa: S310 – adres sprawdzony w _check_url
            url,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": USER_AGENT,
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
        response = self._open(request, timeout)
        final = getattr(response, "geturl", lambda: url)()
        try:
            _check_url(final)  # także po przekierowaniach
        except UpdateError:
            response.close()
            raise
        return response

    def _get(self, url: str, timeout: float, limit: int) -> bytes:
        with self._request(url, timeout) as response:
            data = response.read(limit + 1)
        if len(data) > limit:
            raise UpdateError("Odpowiedź serwera aktualizacji jest za duża.")
        return data

    # --- sprawdzanie -----------------------------------------------------------------
    def _latest(self) -> ReleaseInfo | None:
        data = json.loads(
            self._get(
                f"{self.api_url}/repos/{self.repo}/releases/latest", CHECK_TIMEOUT, MAX_RELEASE_JSON
            )
        )
        if not isinstance(data, dict) or data.get("draft") or data.get("prerelease"):
            return None
        version = str(data.get("tag_name", "")).strip().removeprefix("v")
        try:
            parse_version(version)
        except ValueError:
            return None
        assets = {str(a.get("name")): a for a in data.get("assets") or [] if isinstance(a, dict)}
        installer = next(
            (
                a
                for name, a in assets.items()
                if (m := INSTALLER_RE.match(name)) and m[1] == version
            ),
            None,
        )
        if installer is None:
            return None
        checksum = assets.get(f"{installer['name']}{CHECKSUM_SUFFIX}")
        page_url = str(data.get("html_url") or "")
        if urlparse(page_url).hostname != "github.com":
            page_url = f"https://github.com/{self.repo}/releases"
        return ReleaseInfo(
            version=version,
            notes=str(data.get("body") or "")[:MAX_NOTES],
            published_at=data.get("published_at"),
            page_url=page_url,
            installer_name=str(installer["name"]),
            installer_size=int(installer.get("size") or 0),
            installer_url=str(installer.get("browser_download_url") or ""),
            checksum_url=str(checksum["browser_download_url"]) if checksum else None,
        )

    def check(self) -> UpdateStatus:
        """Sprawdza najnowsze wydanie. Każdy błąd (brak sieci, GitHub) jest pomijany po cichu."""
        if not self.enabled:
            return self.status()
        with self._lock:
            busy = self._status in ("downloading", "ready")
            if not busy:
                self._status = "checking"
        if busy:
            return self.status()
        try:
            release = self._latest()
        except Exception as exc:  # noqa: BLE001 – praca offline: bez błędu dla użytkownika
            log.info("Sprawdzanie aktualizacji pominięte (%s).", type(exc).__name__)
            with self._lock:
                self._status = "available" if self._release else "idle"
                self._check_failed = True
                self._checked_at = datetime.now(UTC)
            return self.status()
        with self._lock:
            self._check_failed = False
            self._checked_at = datetime.now(UTC)
            if release is not None and is_newer(release.version, self.current_version):
                self._status, self._release, self._error = "available", release, None
            else:
                self._status, self._release = "up_to_date", None
        return self.status()

    def check_in_background(self) -> threading.Thread | None:
        if not self.enabled:
            return None
        thread = threading.Thread(target=self.check, name="update-check", daemon=True)
        thread.start()
        return thread

    # --- pobieranie ------------------------------------------------------------------
    def _begin_download(self) -> None:
        with self._lock:
            if self._release is None or self._status not in ("available", "error"):
                raise UpdateError("Brak aktualizacji do pobrania.")
            self._status, self._error, self._downloaded = "downloading", None, 0
            self._total = self._release.installer_size

    def start_download(self) -> threading.Thread:
        self._begin_download()
        thread = threading.Thread(target=self._download, name="update-download", daemon=True)
        thread.start()
        return thread

    def download(self) -> UpdateStatus:
        """Pobranie synchroniczne (testy)."""
        self._begin_download()
        self._download()
        return self.status()

    def _download(self) -> None:
        release = self._release
        assert release is not None
        self.download_dir.mkdir(parents=True, exist_ok=True)
        target = self.download_dir / release.installer_name
        part = target.with_name(target.name + ".part")
        try:
            if not release.checksum_url:
                raise UpdateError(
                    "Wydanie nie zawiera pliku .sha256, więc nie da się sprawdzić instalatora. "
                    "Aktualizację przerwano."
                )
            expected = parse_checksum(
                self._get(release.checksum_url, DOWNLOAD_TIMEOUT, MAX_CHECKSUM_FILE).decode(
                    "utf-8", "replace"
                ),
                release.installer_name,
            )
            digest = hashlib.sha256()
            size = 0
            with self._request(release.installer_url, DOWNLOAD_TIMEOUT) as response:
                total = int(getattr(response, "headers", {}).get("Content-Length") or 0)
                with self._lock:
                    self._total = total or release.installer_size
                with part.open("wb") as out:
                    for block in iter(lambda: response.read(CHUNK), b""):
                        size += len(block)
                        if size > MAX_INSTALLER:
                            raise UpdateError("Plik instalatora jest za duży.")
                        digest.update(block)
                        out.write(block)
                        with self._lock:
                            self._downloaded = size
            if digest.hexdigest() != expected:
                raise UpdateError(
                    "Suma kontrolna SHA-256 pobranego instalatora nie zgadza się z plikiem "
                    ".sha256 z wydania. Instalator usunięto, aktualizację przerwano."
                )
            part.replace(target)
            with self._lock:
                self._verified = (target, expected)
                self._status = "ready"
        except Exception as exc:  # noqa: BLE001
            part.unlink(missing_ok=True)
            message = (
                str(exc)
                if isinstance(exc, UpdateError)
                else "Nie udało się pobrać aktualizacji. Sprawdź połączenie z internetem."
            )
            log.info("Pobieranie aktualizacji przerwane (%s).", type(exc).__name__)
            with self._lock:
                self._status, self._error = "error", message

    def verified_installer(self) -> Path | None:
        """Ścieżka instalatora, jeśli plik nadal ma sumę sprawdzoną przy pobraniu."""
        with self._lock:
            verified = self._verified
        if verified is None:
            return None
        path, expected = verified
        try:
            ok = path.is_file() and sha256_file(path) == expected
        except OSError:
            ok = False
        if not ok:
            with self._lock:
                self._verified = None
                self._status = "error"
                self._error = "Pobrany instalator zmienił się albo zniknął. Pobierz go ponownie."
            return None
        return path

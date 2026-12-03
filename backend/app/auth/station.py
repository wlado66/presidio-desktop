"""Ochrona lokalnego API w trybie stanowiskowym.

Backend stanowiska słucha na 127.0.0.1, ale to nie wystarcza: na ten port mogą wysyłać
żądania strony WWW otwarte w przeglądarce (CSRF, DNS rebinding) oraz inni użytkownicy
tego samego komputera (np. serwer terminali). Dlatego launcher tworzy ``StationGuard``:

- jednorazowy token wejścia, przekazany tylko do okna aplikacji w adresie startowym
  ``/api/station/enter?t=…``; w zamian okno dostaje ciasteczko HttpOnly, SameSite=Strict
  z osobnym, losowym sekretem sesji,
- każde żądanie ``/api`` (poza ``/api/health``) wymaga tego ciasteczka,
- nagłówek ``Host`` musi wskazywać ``127.0.0.1:<port>`` lub ``localhost:<port>``
  (DNS rebinding), a żądania zmieniające dane nie mogą mieć obcego ``Origin``.

Tokeny powstają w procesie launchera i nie trafiają do plików, wiersza poleceń ani logów.
"""

from __future__ import annotations

import hmac
import secrets
import threading
from dataclasses import dataclass, field

STATION_COOKIE = "anonimizator_stanowisko"
ENTER_PATH = "/api/station/enter"
ENTER_PARAM = "t"


@dataclass
class StationGuard:
    port: int
    enter_token: str = field(default_factory=lambda: secrets.token_urlsafe(32), repr=False)
    session_secret: str = field(default_factory=lambda: secrets.token_urlsafe(32), repr=False)
    _used: bool = field(default=False, repr=False)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    @property
    def allowed_hosts(self) -> set[str]:
        return {f"127.0.0.1:{self.port}", f"localhost:{self.port}"}

    @property
    def allowed_origins(self) -> set[str]:
        return {f"http://{host}" for host in self.allowed_hosts}

    def enter_url(self) -> str:
        """Adres startowy okna aplikacji."""
        return f"http://127.0.0.1:{self.port}{ENTER_PATH}?{ENTER_PARAM}={self.enter_token}"

    def host_ok(self, host: str | None) -> bool:
        return (host or "").lower() in self.allowed_hosts

    def origin_ok(self, origin: str | None) -> bool:
        """Brak nagłówka Origin jest dozwolony (żądania tego samego pochodzenia GET/HEAD)."""
        return origin is None or origin.lower() in self.allowed_origins

    def redeem(self, token: str | None) -> bool:
        """Token wejścia działa tylko raz; kolejne użycie (także poprawnego) jest odrzucane."""
        with self._lock:
            if self._used or not token or not hmac.compare_digest(token, self.enter_token):
                return False
            self._used = True
            return True

    def session_ok(self, cookie: str | None) -> bool:
        return bool(cookie) and hmac.compare_digest(cookie or "", self.session_secret)

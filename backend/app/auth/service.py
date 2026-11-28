"""Logowanie (tryb serwerowy): Active Directory przez LDAPS i awaryjne konto lokalne.

- Bind na konto użytkownika (UPN ``login@domena``), bez konta technicznego.
- Role z grup AD (także zagnieżdżonych, reguła LDAP_MATCHING_RULE_IN_CHAIN).
- Hasło nigdy nie jest zapisywane ani logowane. Puste hasło jest odrzucane przed bindem
  (AD traktuje bind z pustym hasłem jako anonimowy i zgłasza sukces).
- Sesja: losowy token w ciasteczku HttpOnly, w bazie tylko jego skrót SHA-256; token CSRF
  w nagłówku ``X-CSRF-Token`` dla żądań zmieniających dane.
"""

from __future__ import annotations

import hashlib
import logging
import os
import secrets
import ssl
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.models import UserSession

logger = logging.getLogger(__name__)

SESSION_COOKIE = "anonimizator_sesja"
CSRF_HEADER = "X-CSRF-Token"
NESTED_GROUPS_RULE = "1.2.840.113556.1.4.1941"

# Role → uprawnienia.
ROLE_USER, ROLE_ADMIN, ROLE_DEANONYMIZE = "user", "admin", "deanonymize"
PERMISSIONS = {
    ROLE_USER: {"anonymize"},
    ROLE_ADMIN: {"anonymize", "admin"},
    ROLE_DEANONYMIZE: {"anonymize", "deanonymize"},
}


class AuthError(Exception):
    def __init__(self, message: str, status: int = 401) -> None:
        super().__init__(message)
        self.status = status


@dataclass
class User:
    login: str
    display_name: str
    roles: list[str] = field(default_factory=list)
    csrf: str = ""

    @property
    def permissions(self) -> set[str]:
        out: set[str] = set()
        for role in self.roles:
            out |= PERMISSIONS.get(role, set())
        return out


def station_user() -> User:
    """Tryb stanowiskowy: jeden użytkownik lokalny ze wszystkimi uprawnieniami."""
    name = os.environ.get("USERNAME") or os.environ.get("USER") or "local"
    return User("local", name, [ROLE_USER, ROLE_ADMIN, ROLE_DEANONYMIZE])


def normalize_login(raw: str) -> str:
    """„DOMENA\\jan.kowalski”, „jan.kowalski@urzad.local”, „Jan.Kowalski” → „jan.kowalski”."""
    login = raw.strip()
    if "\\" in login:
        login = login.split("\\", 1)[1]
    if "@" in login:
        login = login.split("@", 1)[0]
    return login.lower()


def roles_from_groups(groups: list[str], settings: Settings) -> list[str]:
    names = {g.lower() for g in groups}
    roles = []
    if settings.group_users.lower() in names:
        roles.append(ROLE_USER)
    if settings.group_admins.lower() in names:
        roles.append(ROLE_ADMIN)
    if settings.group_deanonymize.lower() in names:
        roles.append(ROLE_DEANONYMIZE)
    return roles


def _cn(dn: str) -> str:
    first = dn.split(",", 1)[0]
    return first[3:] if first.upper().startswith("CN=") else first


# --- Active Directory ----------------------------------------------------------------
def ldap_authenticate(login: str, password: str, settings: Settings) -> User:
    """Bind na konto użytkownika i odczyt grup. Zwraca użytkownika z rolami."""
    import ldap3
    from ldap3.core.exceptions import LDAPException

    if not (settings.ldap_url and settings.ldap_domain and settings.ldap_base_dn):
        raise AuthError("Logowanie przez Active Directory nie jest skonfigurowane.", 503)
    tls = ldap3.Tls(
        validate=ssl.CERT_REQUIRED,
        version=ssl.PROTOCOL_TLS_CLIENT,
        ca_certs_file=str(settings.ldap_ca_file) if settings.ldap_ca_file else None,
    )
    server = ldap3.Server(
        settings.ldap_url,
        use_ssl=settings.ldap_url.lower().startswith("ldaps://"),
        tls=tls,
        connect_timeout=settings.ldap_timeout,
        get_info=ldap3.NONE,
    )
    try:
        conn = ldap3.Connection(
            server,
            user=f"{login}@{settings.ldap_domain}",
            password=password,
            authentication=ldap3.SIMPLE,
            receive_timeout=settings.ldap_timeout,
            raise_exceptions=False,
        )
        if not server.ssl:
            # ldap:// tylko ze StartTLS: hasło nigdy nie idzie otwartym tekstem.
            conn.open()
            if not conn.start_tls():
                raise AuthError("Nie udało się zestawić szyfrowanego połączenia z AD.", 503)
        if not conn.bind():
            raise AuthError("Nieprawidłowy login lub hasło.")
        display, groups = directory_lookup(conn, login, settings.ldap_base_dn)
        conn.unbind()
    except LDAPException as exc:
        logger.warning("Błąd połączenia z kontrolerem domeny: %s", type(exc).__name__)
        raise AuthError("Brak połączenia z kontrolerem domeny. Spróbuj ponownie.", 503) from exc
    return User(login, display, roles_from_groups(groups, settings))


def directory_lookup(conn: Any, login: str, base_dn: str) -> tuple[str, list[str]]:
    """Nazwa wyświetlana i grupy (bezpośrednie i zagnieżdżone) na związanym połączeniu."""
    from ldap3.utils.conv import escape_filter_chars

    conn.search(
        base_dn,
        f"(&(objectClass=user)(sAMAccountName={escape_filter_chars(login)}))",
        attributes=["displayName", "memberOf"],
    )
    if not conn.entries:
        raise AuthError("Nie znaleziono konta w katalogu.")
    entry = conn.entries[0]
    user_dn = entry.entry_dn
    display = (
        str(entry.displayName.value)
        if "displayName" in entry and entry.displayName.value
        else login
    )
    groups = [_cn(str(g)) for g in (entry.memberOf.values if "memberOf" in entry else [])]
    # Grupy zagnieżdżone (np. Presidio-Users zawiera grupę wydziału).
    conn.search(
        base_dn,
        f"(member:{NESTED_GROUPS_RULE}:={escape_filter_chars(user_dn)})",
        attributes=["cn"],
    )
    groups += [str(e.cn.value) for e in conn.entries if "cn" in e]
    return display, groups


# --- konto awaryjne --------------------------------------------------------------------
_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def local_admin_authenticate(login: str, password: str, settings: Settings) -> User | None:
    """Konto awaryjne: tylko gdy skonfigurowano skrót hasła. None = to nie jest to konto."""
    if not settings.local_admin_hash or login != settings.local_admin_user.lower():
        return None
    try:
        _hasher.verify(settings.local_admin_hash, password)
    except (VerificationError, InvalidHashError) as exc:
        raise AuthError("Nieprawidłowy login lub hasło.") from exc
    return User(login, "Administrator awaryjny", [ROLE_USER, ROLE_ADMIN])


# --- ograniczenie prób -------------------------------------------------------------------
class LoginThrottle:
    """Po N nieudanych próbach w oknie czasowym kolejne są odrzucane bez pytania AD."""

    def __init__(self, limit: int, window_minutes: int) -> None:
        self.limit, self.window = limit, window_minutes * 60
        self._failures: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _recent(self, login: str) -> deque[float]:
        q = self._failures[login]
        cutoff = time.monotonic() - self.window
        while q and q[0] < cutoff:
            q.popleft()
        return q

    def check(self, login: str) -> None:
        with self._lock:
            if len(self._recent(login)) >= self.limit:
                raise AuthError(
                    "Zbyt wiele nieudanych prób logowania. Spróbuj za kilka minut.", 429
                )

    def failed(self, login: str) -> None:
        with self._lock:
            self._recent(login).append(time.monotonic())

    def reset(self, login: str) -> None:
        with self._lock:
            self._failures.pop(login, None)


def authenticate(login_raw: str, password: str, settings: Settings) -> User:
    login = normalize_login(login_raw)
    if not login or not password:
        raise AuthError("Podaj login i hasło.")
    user = local_admin_authenticate(login, password, settings)
    if user is None:
        user = ldap_authenticate(login, password, settings)
    if ROLE_USER not in user.roles and ROLE_ADMIN not in user.roles:
        raise AuthError(
            f"Konto nie ma dostępu do aplikacji (wymagana grupa {settings.group_users}).", 403
        )
    return user


# --- sesje ---------------------------------------------------------------------------------
def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(session: Session, user: User) -> tuple[str, User]:
    token = secrets.token_urlsafe(32)
    user.csrf = secrets.token_urlsafe(24)
    session.add(
        UserSession(
            token_hash=_hash(token),
            login=user.login,
            display_name=user.display_name,
            roles=user.roles,
            csrf=user.csrf,
        )
    )
    session.commit()
    return token, user


def load_session(session: Session, token: str, settings: Settings) -> User | None:
    row = session.get(UserSession, _hash(token))
    if row is None:
        return None
    now = datetime.now(UTC)
    last = row.last_seen if row.last_seen.tzinfo else row.last_seen.replace(tzinfo=UTC)
    if now - last > timedelta(hours=settings.session_hours):
        session.delete(row)
        session.commit()
        return None
    if now - last > timedelta(minutes=1):  # nie zapisujemy przy każdym żądaniu
        row.last_seen = now
        session.commit()
    return User(row.login, row.display_name, list(row.roles), row.csrf)


def end_session(session: Session, token: str) -> None:
    session.execute(delete(UserSession).where(UserSession.token_hash == _hash(token)))
    session.commit()


def purge_sessions(session: Session, settings: Settings) -> int:
    cutoff = datetime.now(UTC) - timedelta(hours=settings.session_hours)
    rows = session.scalars(select(UserSession).where(UserSession.last_seen < cutoff)).all()
    for row in rows:
        session.delete(row)
    session.commit()
    return len(rows)

"""Błędy bez danych z dokumentów w trwałych miejscach: dzienniku, bazie, raportach CSV.

Komunikat wyjątku z biblioteki może zawierać fragment przetwarzanego tekstu (np.
``ValueError: invalid literal …: 'Jan Kowalski'``). Użytkownik, który właśnie pracuje na
swoim pliku, może go zobaczyć w odpowiedzi API, ale nie może on trafić do:

- dziennika technicznego (``logger.exception``, błędy uvicorn) – ``install()`` podmienia
  fabrykę rekordów logowania tak, że traceback zawiera ramki (plik, wiersz, kod), a zamiast
  komunikatów wyjątków tylko ich typy,
- dziennika na poziomie DEBUG – loggery Presidio z treścią tekstu są wyciszone,
- tabeli ``jobs`` w SQLite, raportu wsadowego i uwag do archiwów – ``public_message()``.
"""

from __future__ import annotations

import logging
import traceback
import zipfile
from types import TracebackType
from typing import Any
from xml.etree.ElementTree import ParseError

from lxml.etree import XMLSyntaxError

OMITTED = "<komunikat pominięty: może zawierać dane z dokumentu>"

# Presidio na poziomie DEBUG zapisuje słowa analizowanego tekstu (np. „Context list is: …”),
# a logger „decision_process” (AnalyzerEngine(log_decision_process=True)) na INFO – wyniki
# z tekstem. Te poziomy blokujemy na stałe, niezależnie od poziomu dziennika aplikacji.
CONTENT_LOGGERS = {
    "presidio-analyzer": logging.INFO,
    "presidio-anonymizer": logging.INFO,
    "presidio-structured": logging.INFO,
    "presidio-image-redactor": logging.INFO,
    "decision_process": logging.WARNING,
}
_MARK = "_anonimizator_safe"


def _own(exc: BaseException) -> bool:
    """Wyjątki aplikacji mają komunikaty pisane przez nas (bez treści dokumentów)."""
    return type(exc).__module__.split(".", 1)[0] == "app"


def public_message(exc: BaseException) -> str:
    """Komunikat, który można zapisać w bazie lub raporcie."""
    if _own(exc) or isinstance(exc, zipfile.BadZipFile):
        return str(exc)
    if isinstance(exc, XMLSyntaxError | ParseError):
        return "Plik zawiera niepoprawny XML albo niedozwolone encje."
    return f"Nieoczekiwany błąd ({type(exc).__name__}). Szczegóły w dzienniku technicznym."


def safe_traceback(
    exc_info: tuple[type[BaseException], BaseException, TracebackType | None],
) -> str:
    """Traceback z łańcuchem przyczyn, bez komunikatów wyjątków i bez wartości zmiennych."""
    chain: list[BaseException] = []
    exc: BaseException | None = exc_info[1]
    while exc is not None and all(exc is not seen for seen in chain):
        chain.append(exc)
        exc = exc.__cause__ or (None if exc.__suppress_context__ else exc.__context__)
    parts: list[str] = []
    for i, item in enumerate(reversed(chain)):
        if i:
            parts.append("\nNastępny wyjątek wystąpił podczas obsługi poprzedniego:\n\n")
        parts.append("Traceback (most recent call last):\n")
        parts.extend(traceback.format_tb(item.__traceback__))
        name = type(item).__module__ + "." + type(item).__qualname__
        parts.append(f"{name}: {OMITTED}\n")
    return "".join(parts).rstrip("\n")


def install() -> None:
    """Włącza bezpieczne tracebacki dla wszystkich loggerów procesu i wycisza loggery
    bibliotek, które zapisują treść dokumentów (idempotentne)."""
    for name, level in CONTENT_LOGGERS.items():
        logger = logging.getLogger(name)
        if logger.level < level:  # NOTSET (0) dziedziczyłby np. DEBUG z dziennika głównego
            logger.setLevel(level)
    previous = logging.getLogRecordFactory()
    if getattr(previous, _MARK, False):
        return

    def factory(*args: Any, **kwargs: Any) -> logging.LogRecord:
        record = previous(*args, **kwargs)
        if record.exc_info and record.exc_info[1] is not None:
            # Formatter użyje gotowego exc_text zamiast formatException (z komunikatami).
            record.exc_text = safe_traceback(record.exc_info)
        return record

    setattr(factory, _MARK, True)
    logging.setLogRecordFactory(factory)

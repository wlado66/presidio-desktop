"""Ochrona przed ReDoS: wyrażenia regularne podawane przez administratora (własne
rozpoznawacze, lista dozwolona w trybie „regex”) sprawdzamy przed zapisem.

Presidio wykonuje wzorce modułem ``regex`` bez limitu czasu, a wątku analizy nie da się
przerwać. Wzorzec z katastrofalnym nawrotem (np. ``(a+)+$``) na zwykłym tekście potrafi
zająć procesor na godziny i zablokować analizę wszystkim użytkownikom serwera.

Sprawdzenie jest heurystyczne: wzorzec uruchamiamy tym samym silnikiem i z tymi samymi
flagami na tekstach, które wywołują nawroty (długie powtórzenia jednego znaku albo pary
znaków z niepasującym zakończeniem), z limitem czasu. Typowe wzorce (numery, sygnatury,
słowa) kończą się w mikrosekundach.
"""

from __future__ import annotations

import time

import regex

# Te same flagi, z którymi Presidio stosuje wzorce (AnalyzerEngine.analyze, regex_flags).
PRESIDIO_FLAGS = regex.DOTALL | regex.MULTILINE | regex.IGNORECASE
PROBE_TIMEOUT = 0.25  # s na jedną próbę
TOTAL_BUDGET = 3.0  # s na cały wzorzec
_BASE_PUMPS = ["a", "A", "1", "0", " ", "\n", "-", ".", "_", "/", "@", "ą", "aa", "a1", "a ", "1 "]
_SUFFIXES = ["!", "\x00", "\n!"]
_LENGTHS = (32, 1000)  # krótki tekst ujawnia nawroty wykładnicze, długi – wielomianowe


class UnsafeRegexError(ValueError):
    pass


def _pumps(pattern: str) -> list[str]:
    """Znaki do powtarzania: ogólne oraz znaki występujące we wzorcu (bez składni)."""
    literal = [c for c in dict.fromkeys(pattern) if c.isalnum() or c in " -._/@:,;#"]
    return list(dict.fromkeys(_BASE_PUMPS + literal[:24]))


def ensure_safe_regex(pattern: str, flags: int = PRESIDIO_FLAGS) -> None:
    """Zgłasza UnsafeRegexError, gdy wzorzec działa podejrzanie wolno (ryzyko ReDoS).

    Wzorzec musi się kompilować (sprawdzane wcześniej przez walidację modelu).
    """
    compiled = regex.compile(pattern, flags)
    deadline = time.monotonic() + TOTAL_BUDGET
    for pump in _pumps(pattern):
        for length in _LENGTHS:
            body = pump * max(1, length // len(pump))
            for suffix in _SUFFIXES:
                if time.monotonic() > deadline:
                    raise UnsafeRegexError(_MESSAGE)
                try:
                    for _ in compiled.finditer(body + suffix, timeout=PROBE_TIMEOUT):
                        pass
                except TimeoutError as exc:
                    raise UnsafeRegexError(_MESSAGE) from exc


_MESSAGE = (
    "Wyrażenie regularne działa zbyt wolno na długim tekście (ryzyko zablokowania analizy, "
    "ReDoS). Unikaj zagnieżdżonych powtórzeń, np. (a+)+ lub (\\w+\\s?)*, i ogranicz liczbę "
    "powtórzeń, np. \\d{2,10}."
)

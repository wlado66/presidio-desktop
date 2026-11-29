"""Wspólne typy obsługi dokumentów."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

Span = tuple[int, int, str]  # [początek, koniec) w tekście segmentu + tekst zastępczy


class UnsupportedFormatError(ValueError):
    """Format pliku nie jest obsługiwany."""


@dataclass(frozen=True)
class Segment:
    """Fragment tekstu dokumentu analizowany osobno (akapit, komórka, nagłówek…).

    id jest stabilny między odczytem a zapisem tego samego pliku.
    location to opis dla użytkownika, np. „Akapit 3”, „Arkusz1!B7”, „Stopka”.
    """

    id: str
    location: str
    text: str


class DocumentHandler(ABC):
    """Odczyt segmentów i zapis kopii z podmienionym tekstem.

    write() nigdy nie zmienia pliku źródłowego: czyta source, zapisuje target.
    """

    extensions: tuple[str, ...] = ()

    @abstractmethod
    def extract(self, source: Path) -> list[Segment]: ...

    @abstractmethod
    def write(self, source: Path, target: Path, replacements: dict[str, str]) -> None:
        """Zapisuje do target dokument, w którym tekst segmentów z replacements jest podmieniony.

        Dla formatów z formatowaniem (DOCX) wartości to pełny nowy tekst segmentu,
        a handler sam rozkłada zmiany na fragmenty formatowania.
        """

    def write_spans(
        self,
        source: Path,
        target: Path,
        replacements: dict[str, str],
        spans: dict[str, list[Span]],
    ) -> dict[str, str]:
        """Zapis, gdy znane są dokładne zakresy wykryć (początek, koniec, tekst zastępczy).

        Formaty z redakcją (PDF, obrazy) zakrywają dokładnie te zakresy; pozostałe
        używają pełnego nowego tekstu segmentu.

        Zwraca tekst dodany do eksportu przez OCR na fragmentach bez redakcji
        (id segmentu → tekst warstwy), do kontroli wykryć przed wydaniem eksportu.
        """
        self.write(source, target, replacements)
        return {}

    def append_note(self, path: Path, lines: list[str]) -> bool:
        """Dopisuje przypis do gotowego eksportu (plik aplikacji, nie oryginał).

        False: format nie pozwala dopisać przypisu bez psucia struktury (np. CSV);
        wtedy przypis trafia do osobnego pliku tekstowego obok eksportu.
        """
        return False

    def export_suffix(self, source: Path) -> str | None:
        """Inne rozszerzenie eksportu niż oryginał (np. paczka Legislatora → .zip)."""
        return None

    def warnings(self, source: Path) -> list[str]:
        """Uwagi dla użytkownika po wczytaniu pliku (np. pominięte elementy archiwum)."""
        return []

    def all_text(self, path: Path) -> str:
        """Cały tekst pliku (do weryfikacji eksportu). Domyślnie suma segmentów."""
        return "\n".join(s.text for s in self.extract(path))

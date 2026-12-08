"""Wspólne typy obsługi dokumentów."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

Span = tuple[int, int, str]  # [początek, koniec) w tekście segmentu + tekst zastępczy
# Tryb „Czarne zacienienie”: maska w eksporcie to spacje niełamiące (są w każdej czcionce,
# Word ich nie zwija ani nie łamie na nich wiersza); czarne tło nadaje obsługa formatu.
MASK = " "
# Wewnętrzny znacznik zacienienia (obszar prywatny Unicode) w tekście zastępczym, żeby obsługa
# formatu odróżniła maskę od spacji niełamiących oryginału. Nigdy nie trafia do eksportu.
MARK = ""
Box = tuple[float, float, float, float]  # x0, y0, x1, y1 jako ułamki szerokości/wysokości strony


def unmark(text: str) -> str:
    """Znaczniki zacienienia → spacje niełamiące (formaty bez tła dla fragmentu tekstu)."""
    return text.replace(MARK, MASK)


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


@dataclass(frozen=True)
class PageWord:
    """Słowo na stronie: zakres w tekście segmentu i ramka (ułamki strony)."""

    start: int
    end: int
    box: Box


@dataclass(frozen=True)
class PageView:
    """Strona PDF albo klatka obrazu do podglądu z zaznaczaniem prostokątów."""

    index: int
    label: str
    width: float  # proporcje strony (punkty PDF albo piksele obrazu)
    height: float
    segment_id: str | None  # segment z tekstem tej strony (None: strona bez tekstu)
    words: list[PageWord]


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
        regions: dict[int, list[Box]] | None = None,
        *,
        blackout: bool = False,
    ) -> dict[str, str]:
        """Zapis, gdy znane są dokładne zakresy wykryć (początek, koniec, tekst zastępczy).

        `blackout`: tryb „Czarne zacienienie” – w tekście zastępczym maskę oznaczają znaki
        `MARK`; w eksporcie stają się spacjami niełamiącymi (`MASK`), którym formaty
        z formatowaniem nadają czarne tło (DOCX, XLSX); PDF zakrywa pola bez etykiet.

        Formaty z redakcją (PDF, obrazy) zakrywają dokładnie te zakresy oraz ręcznie
        zaznaczone prostokąty `regions` (numer strony → ramki); pozostałe formaty używają
        pełnego nowego tekstu segmentu i nie mają stron.

        Zwraca tekst dodany do eksportu przez OCR na fragmentach bez redakcji
        (id segmentu → tekst warstwy), do kontroli wykryć przed wydaniem eksportu.
        """
        if blackout:
            replacements = {k: unmark(v) for k, v in replacements.items()}
        self.write(source, target, replacements)
        return {}

    def pages(self, source: Path) -> list[PageView]:
        """Strony do podglądu z prostokątami (PDF, obrazy). Inne formaty: brak stron."""
        return []

    def render_page(self, source: Path, index: int, max_px: int) -> bytes:
        """Obraz PNG strony do podglądu (dłuższy bok najwyżej `max_px` pikseli)."""
        raise UnsupportedFormatError("Ten format nie ma podglądu stron.")

    def render_redacted(
        self, source: Path, index: int, spans: list[Span], regions: list[Box], max_px: int
    ) -> bytes:
        """Podgląd PNG strony po zakryciu zakresów `spans` i prostokątów `regions`
        (bez zapisu eksportu). Na razie tylko obrazy."""
        raise UnsupportedFormatError("Ten format nie ma podglądu wyniku.")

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

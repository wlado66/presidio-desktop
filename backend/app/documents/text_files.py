"""Pliki tekstowe: TXT i CSV (kodowanie UTF-8 lub Windows-1250)."""

from __future__ import annotations

import csv
import io
import re
from pathlib import Path

from app.documents.base import DocumentHandler, Segment

ENCODINGS = ("utf-8", "cp1250")


def read_text(path: Path) -> tuple[str, str]:
    """Zwraca (tekst, kodowanie). Próbuje UTF-8, potem Windows-1250 (polskie Windows)."""
    data = path.read_bytes()
    if data.startswith(b"\xef\xbb\xbf"):
        return data.decode("utf-8-sig"), "utf-8-sig"
    for enc in ENCODINGS:
        try:
            return data.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1"), "latin-1"


class TxtHandler(DocumentHandler):
    """Akapity oddzielone pustą linią są osobnymi segmentami (łatwiejszy przegląd).

    Separatory zostają nietknięte, więc poza podmienionymi fragmentami plik jest identyczny.
    """

    extensions = (".txt",)
    _SEPARATOR = re.compile(r"(\r?\n[ \t]*\r?\n)")

    def _parts(self, text: str) -> list[str]:
        return self._SEPARATOR.split(text)  # parzyste indeksy: akapity, nieparzyste: separatory

    def extract(self, source: Path) -> list[Segment]:
        text, _ = read_text(source)
        parts = self._parts(text)
        return [
            Segment(id=f"p{i // 2}", location=f"Akapit {i // 2 + 1}", text=parts[i])
            for i in range(0, len(parts), 2)
            if parts[i].strip()
        ]

    def write(self, source: Path, target: Path, replacements: dict[str, str]) -> None:
        text, enc = read_text(source)
        parts = self._parts(text)
        for i in range(0, len(parts), 2):
            key = f"p{i // 2}"
            if key in replacements:
                parts[i] = replacements[key]
        with target.open("w", encoding=enc, newline="") as f:
            f.write("".join(parts))

    def append_note(self, path: Path, lines: list[str]) -> bool:
        text, enc = read_text(path)
        nl = "\r\n" if "\r\n" in text else "\n"
        body = text.rstrip("\r\n")
        note = nl.join(lines)
        try:
            note.encode(enc)
        except UnicodeEncodeError:
            enc = "utf-8"
        with path.open("w", encoding=enc, newline="") as f:
            f.write(f"{body}{nl}{nl}{note}{nl}")
        return True


class CsvHandler(DocumentHandler):
    """Każda niepusta komórka to segment; separator wykrywany automatycznie."""

    extensions = (".csv",)

    def _read(self, source: Path) -> tuple[list[list[str]], csv.Dialect | type[csv.Dialect], str]:
        text, enc = read_text(source)
        try:
            dialect: csv.Dialect | type[csv.Dialect] = csv.Sniffer().sniff(
                text[:8192], delimiters=";,\t|"
            )
        except csv.Error:
            dialect = csv.excel
        rows = list(csv.reader(io.StringIO(text, newline=""), dialect))
        return rows, dialect, enc

    def extract(self, source: Path) -> list[Segment]:
        rows, _, _ = self._read(source)
        return [
            Segment(id=f"r{r}c{c}", location=f"Wiersz {r + 1}, kolumna {c + 1}", text=value)
            for r, row in enumerate(rows)
            for c, value in enumerate(row)
            if value.strip()
        ]

    def write(self, source: Path, target: Path, replacements: dict[str, str]) -> None:
        rows, dialect, enc = self._read(source)
        for r, row in enumerate(rows):
            for c in range(len(row)):
                key = f"r{r}c{c}"
                if key in replacements:
                    row[c] = replacements[key]
        with target.open("w", encoding=enc, newline="") as f:
            csv.writer(f, dialect).writerows(rows)

"""XLSX: komórki tekstowe i liczbowe (np. PESEL zapisany jako liczba), komentarze, nazwy arkuszy.

Tryb „Czarne zacienienie”: maska to spacje niełamiące (U+00A0), a komórka z maską dostaje
czarne wypełnienie. Excel nie ma tła dla fragmentu tekstu komórki, więc przy zacienieniu
fragmentu pozostały tekst komórki ma białą czcionkę (czytelny na czarnym tle).
"""

from __future__ import annotations

import copy
import re
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl.comments import Comment
from openpyxl.styles import PatternFill

from app.documents.archive_limits import check_office_package
from app.documents.base import MARK, Box, DocumentHandler, Segment, Span, unmark

BLACK = "FF000000"
WHITE = "FFFFFFFF"


def load_workbook(path: Path) -> Any:
    """Otwiera XLSX po kontroli archiwum (bomba ZIP).

    Plik otwieramy sami i zawsze zamykamy: openpyxl po błędzie parsowania zostawia archiwum
    otwarte, a na Windows nie dałoby się wtedy usunąć kopii roboczej z danymi osobowymi.
    """
    check_office_package(path)
    with open(path, "rb") as f:
        return openpyxl.load_workbook(f)


_INVALID_TITLE = re.compile(r"[\[\]:*?/\\]")


def _cell_text(value: Any) -> str | None:
    if isinstance(value, str):
        return None if value.startswith("=") else value  # formuły pomijamy
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    return None


NOTE_SHEET = "Wyłączenie jawności"


def _shade_cell(cell: Any, marked: str) -> None:
    """Zacienienie komórki: maska ze spacji niełamiących i czarne wypełnienie.

    Czcionka czarna, gdy zakryta jest cała komórka; biała, gdy zostaje inny tekst."""
    cell.value = unmark(marked)
    cell.fill = PatternFill(fill_type="solid", start_color=BLACK, end_color=BLACK)
    font = copy.copy(cell.font)
    font.color = WHITE if marked.strip(MARK + " \r\n\t") else BLACK
    cell.font = font


def clear_metadata(wb: Any) -> None:
    """Usuwa autora, tytuł i inne metadane skoroszytu."""
    props = wb.properties
    for name in (
        "creator",
        "lastModifiedBy",
        "title",
        "subject",
        "description",
        "keywords",
        "category",
        "identifier",
        "contentStatus",
        "version",
    ):
        setattr(props, name, None)


class XlsxHandler(DocumentHandler):
    extensions = (".xlsx",)

    def _segments(self, wb: Any) -> list[tuple[Segment, Any]]:
        out: list[tuple[Segment, Any]] = []
        for s_idx, ws in enumerate(wb.worksheets):
            out.append(
                (Segment(f"s{s_idx}:title", f"Nazwa arkusza {s_idx + 1}", ws.title), ("title", ws))
            )
            for row in ws.iter_rows():
                for cell in row:
                    text = _cell_text(cell.value)
                    if text and text.strip():
                        out.append(
                            (
                                Segment(
                                    f"s{s_idx}:{cell.coordinate}",
                                    f"{ws.title}!{cell.coordinate}",
                                    text,
                                ),
                                ("cell", cell),
                            )
                        )
                    if cell.comment is not None and cell.comment.text.strip():
                        out.append(
                            (
                                Segment(
                                    f"s{s_idx}:{cell.coordinate}:comment",
                                    f"{ws.title}!{cell.coordinate} (komentarz)",
                                    cell.comment.text,
                                ),
                                ("comment", cell),
                            )
                        )
        return out

    def extract(self, source: Path) -> list[Segment]:
        wb = load_workbook(source)
        return [seg for seg, _ in self._segments(wb)]

    def write(self, source: Path, target: Path, replacements: dict[str, str]) -> None:
        self._write(source, target, replacements, blackout=False)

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
        self._write(source, target, replacements, blackout=blackout)
        return {}

    def _write(
        self, source: Path, target: Path, replacements: dict[str, str], *, blackout: bool
    ) -> None:
        wb = load_workbook(source)
        used_titles = {ws.title for ws in wb.worksheets}
        for seg, (kind, obj) in self._segments(wb):
            new = replacements.get(seg.id)
            if new is None or new == seg.text:
                continue
            if kind == "cell" and blackout and MARK in new:
                _shade_cell(obj, new)
                continue
            new = unmark(new)  # komentarze i nazwy arkuszy: same spacje niełamiące
            if kind == "cell":
                obj.value = new
            elif kind == "comment":
                obj.comment = Comment(new, "Anonimizator")
            else:
                title = _INVALID_TITLE.sub("_", new)[:31] or "Arkusz"
                base, n = title, 2
                while title in used_titles - {obj.title}:
                    suffix = f" ({n})"
                    title = base[: 31 - len(suffix)] + suffix
                    n += 1
                used_titles.discard(obj.title)
                obj.title = title
                used_titles.add(title)
        # Autorzy komentarzy i metadane skoroszytu.
        for ws in wb.worksheets:
            for row in ws.iter_rows():
                for cell in row:
                    if cell.comment is not None:
                        cell.comment = Comment(cell.comment.text, "Anonimizator")
        clear_metadata(wb)
        wb.save(target)

    def append_note(self, path: Path, lines: list[str]) -> bool:
        wb = load_workbook(path)
        used = {ws.title for ws in wb.worksheets}
        title, n = NOTE_SHEET, 2
        while title in used:
            title = f"{NOTE_SHEET} ({n})"
            n += 1
        ws = wb.create_sheet(title)
        for row, line in enumerate(lines, start=1):
            ws.cell(row=row, column=1, value=line)
        ws.column_dimensions["A"].width = 120
        wb.save(path)
        return True

    def all_text(self, path: Path) -> str:
        wb = load_workbook(path)
        texts = [seg.text for seg, _ in self._segments(wb)]
        p = wb.properties
        texts += [p.creator or "", p.lastModifiedBy or "", p.title or "", p.subject or ""]
        return "\n".join(texts)

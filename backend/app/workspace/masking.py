"""Sposób anonimizacji przy eksporcie: etykiety (operatory profilu) albo czarne zacienienie.

W trybie „Czarne zacienienie” każdy zaznaczony fragment jest zastępowany znacznikami
maski `MARK` (tyle, ile znaków miał oryginał, albo stała liczba z ustawień). Obsługa formatu
zamienia je na spacje niełamiące i nadaje im czarne tło (DOCX, XLSX) albo zakrywa fragment
czarnym polem redakcji (PDF, obrazy); w formatach bez koloru (TXT, CSV, XML) zostają same
spacje niełamiące.
Oryginalne wartości nie trafiają do eksportu; mapowanie (gdzie i co zakryto) zostaje
tylko w stanie pliku roboczego (stan.json), obok kopii oryginału.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.documents.base import MARK, Span
from app.text.service import Detection
from app.workspace.models import MaskedEntry

ExportStyle = Literal["labels", "blackout"]
MAX_BLOCK_LENGTH = 50
# Znaki zachowywane przy zacienieniu na długość oryginału (układ akapitu i komórki).
_KEEP = "\r\n\t"


class MaskingOptions(BaseModel):
    """Ustawienia sposobu anonimizacji (zapamiętywane w preferencjach użytkownika)."""

    style: ExportStyle = "labels"
    # None: tyle znaków maski, ile miał oryginał; liczba: zawsze tyle znaków.
    block_length: int | None = Field(default=None, ge=1, le=MAX_BLOCK_LENGTH)


def block_text(value: str, block_length: int | None = None) -> str:
    """Znaczniki maski w miejsce wartości. Na długość oryginału zachowuje łamania i tabulatory."""
    if block_length is not None:
        return MARK * block_length
    return "".join(c if c in _KEEP else MARK for c in value)


def blackout(
    text: str, detections: list[Detection], block_length: int | None = None
) -> tuple[str, list[Span], list[MaskedEntry]]:
    """Tekst segmentu z zacienionymi wykryciami, zakresy do redakcji i mapowanie.

    Nakładające się wykrycia łączymy w jeden zakres (jak anonimizator przy etykietach).
    Zakresy (spans) dotyczą tekstu oryginalnego; w mapowaniu zapisujemy też położenie
    zacienienia w nowym tekście (przy stałej długości przesuwa się).
    """
    merged: list[list[int]] = []
    types: list[list[str]] = []
    for d in sorted(detections, key=lambda d: (d.start, d.end)):
        if merged and d.start < merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], d.end)
            if d.entity_type not in types[-1]:
                types[-1].append(d.entity_type)
        else:
            merged.append([d.start, d.end])
            types.append([d.entity_type])
    parts: list[str] = []
    spans: list[Span] = []
    entries: list[MaskedEntry] = []
    pos = 0
    out_len = 0
    for (start, end), entity_types in zip(merged, types, strict=True):
        parts.append(text[pos:start])
        out_len += start - pos
        blocks = block_text(text[start:end], block_length)
        spans.append((start, end, blocks))
        entries.append(
            MaskedEntry(
                start=start,
                end=end,
                masked_start=out_len,
                masked_end=out_len + len(blocks),
                entity_types=entity_types,
                value=text[start:end],
            )
        )
        parts.append(blocks)
        out_len += len(blocks)
        pos = end
    parts.append(text[pos:])
    return "".join(parts), spans, entries

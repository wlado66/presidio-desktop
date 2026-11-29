"""Kontrola wykryć w warstwie OCR dodanej przy eksporcie do stron skanu bez redakcji.

Eksport PDF dodaje do każdej strony skanu niewidoczną warstwę tekstu z OCR, także do
strony, na której nic nie redagujemy. Ten tekst nie może trafić do wyniku po cichu: przed
wydaniem eksportu analizujemy go tym samym profilem. Wykrycie, które nie pokrywa się
z żadnym wykryciem z przeglądu (zaznaczonym albo odznaczonym), jest dopisywane do
przeglądu do decyzji użytkownika, a eksport jest wstrzymywany.

Pozycje z warstwy eksportu przenosimy na tekst segmentu (OCR z wczytania) przez
dopasowanie obu tekstów, bo dwa przebiegi Tesseracta mogą się drobno różnić.
"""

from __future__ import annotations

import difflib
from dataclasses import dataclass, field

from presidio_analyzer import AnalyzerEngine

from app.profiles.schemas import ProfileData
from app.text import service as text_service
from app.workspace.models import SegmentState

RECOGNIZER = "Kontrola OCR przy eksporcie"
EXPLANATION = (
    "Wykryte przy eksporcie w warstwie tekstu OCR strony bez redakcji. "
    "Zdecyduj, czy zakryć tę wartość, i wyeksportuj plik ponownie."
)


@dataclass
class CheckResult:
    added: dict[str, list[text_service.Detection]] = field(default_factory=dict)
    unplaced: list[str] = field(default_factory=list)  # uwagi (bez wartości)

    @property
    def count(self) -> int:
        return sum(len(v) for v in self.added.values()) + len(self.unplaced)


def _position_map(layer: str, text: str) -> list[int | None]:
    """Dla każdego znaku warstwy: pozycja tego samego znaku w tekście segmentu."""
    out: list[int | None] = [None] * len(layer)
    matcher = difflib.SequenceMatcher(a=layer, b=text, autojunk=False)
    for a, b, size in matcher.get_matching_blocks():
        for k in range(size):
            out[a + k] = b + k
    return out


def _map_range(
    positions: list[int | None], text: str, start: int, end: int
) -> tuple[int, int] | None:
    mapped = [p for p in positions[start:end] if p is not None]
    if not mapped:
        return None
    s, e = min(mapped), max(mapped) + 1
    while s > 0 and text[s - 1].isalnum():  # do granic słów
        s -= 1
    while e < len(text) and text[e].isalnum():
        e += 1
    return s, e


def _where(seg_id: str) -> str:
    prefix, _, page = seg_id.rpartition("/")
    label = f"Strona {int(page[1:]) + 1}" if page[:1] == "p" and page[1:].isdigit() else page
    return f"{prefix}/{label}" if prefix else label


def _unplaced(where: str, entity: str) -> str:
    return (
        f"{where}: kontrola OCR przy eksporcie wykryła {entity}, którego nie da się wskazać "
        "w tekście z przeglądu. Sprawdź tę stronę w eksporcie wzrokowo."
    )


def check_layers(
    segments: list[SegmentState],
    layers: dict[str, str],
    analyzer: AnalyzerEngine,
    profile: ProfileData,
) -> CheckResult:
    result = CheckResult()
    by_id = {s.id: s for s in segments}
    for seg_id, layer in layers.items():
        if not layer.strip():
            continue
        segment = by_id.get(seg_id)
        found = text_service.analyze(analyzer, layer, profile)
        if not found:
            continue
        if segment is None:  # OCR przy wczytaniu nie odczytał tej strony
            result.unplaced += [_unplaced(_where(seg_id), d.entity_type) for d in found]
            continue
        positions = _position_map(layer, segment.text)
        taken = [(d.start, d.end) for d in segment.detections]
        for d in found:
            span = _map_range(positions, segment.text, d.start, d.end)
            if span is None:
                result.unplaced.append(_unplaced(segment.location, d.entity_type))
                continue
            s, e = span
            if any(s < te and e > ts for ts, te in taken):
                continue  # już w przeglądzie (zaznaczone albo świadomie odznaczone)
            taken.append((s, e))
            result.added.setdefault(seg_id, []).append(
                text_service.Detection(
                    entity_type=d.entity_type,
                    start=s,
                    end=e,
                    score=d.score,
                    text=segment.text[s:e],
                    explanation=text_service.Explanation(
                        recognizer=RECOGNIZER,
                        original_score=d.score,
                        textual_explanation=EXPLANATION,
                    ),
                )
            )
    return result

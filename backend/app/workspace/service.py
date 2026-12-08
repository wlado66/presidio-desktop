"""Pliki robocze: kopia oryginału + stan przeglądu, eksport zanonimizowanego pliku.

Zasady (CLAUDE.md, „Pliki: oryginał, plik roboczy, eksport”):
- oryginał tylko do odczytu, suma SHA-256 sprawdzana po eksporcie,
- praca wyłącznie na kopii w katalogu roboczym, stan w stan.json,
- eksport zawsze do nowego pliku, bez nadpisywania i nigdy w miejsce oryginału.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import uuid
from collections import Counter
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from presidio_analyzer import AnalyzerEngine
from presidio_anonymizer import AnonymizerEngine

from app.core.safe_errors import public_message
from app.documents.base import Box, PageView, Span
from app.documents.footnote import note_file_name
from app.documents.image_files import ImageHandler
from app.documents.image_reversible import sidecar_name
from app.documents.pdf_redact import PdfHandler
from app.documents.registry import handler_for
from app.profiles.schemas import ProfileData
from app.text import service as text_service
from app.workspace import files, masking
from app.workspace.masking import MaskingOptions
from app.workspace.models import (
    ExportInfo,
    ManualAction,
    ManualChange,
    MaskingMap,
    Region,
    SegmentState,
    WorkItem,
    WorkItemSummary,
    now,
)
from app.workspace.ocr_check import RECOGNIZER, check_layers

STATE_FILE = "stan.json"
REPLACE_RETRIES = 20
COPY_STEM = "kopia"
EXPORT_DIR = "eksport"


def _spans(detections: list[text_service.Detection], items: list[Any]) -> list[Span]:
    """Zakresy wykryć w tekście segmentu z tekstem zastępczym (do redakcji PDF i obrazów).

    Anonimizator łączy nakładające się wykrycia, więc łączymy je tak samo; gdy liczba
    się zgadza, tekst zastępczy bierzemy z wyników anonimizatora (kolejność wg pozycji).
    """
    merged: list[list[int]] = []
    for d in sorted(detections, key=lambda d: (d.start, d.end)):
        if merged and d.start < merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], d.end)
        else:
            merged.append([d.start, d.end])
    labels = [i.text for i in items] if len(items) == len(merged) else [""] * len(merged)
    return [(a, b, label) for (a, b), label in zip(merged, labels, strict=True)]


MIN_PROPAGATED_LEN = 4
MIN_DETECTED_SHARE = 0.25


def propagate_detections(segments: list[SegmentState]) -> int:
    """Dopisuje wykrycia dla pozostałych wystąpień wartości wykrytych gdzie indziej w pliku.

    Np. nazwisko rozpoznane w treści aktu, a pominięte w podpisie załącznika. Dopasowanie
    całych słów z zachowaniem wielkości liter. Wartość, którą silnik wykrył tylko w małej
    części wystąpień (< 25%), uznajemy za prawdopodobną pomyłkę i nie powielamy jej
    (np. nazwa miasta raz rozpoznana jako osoba). Zwraca liczbę dopisanych wykryć.
    """
    known: dict[str, tuple[str, float]] = {}
    detected_count: dict[str, int] = {}
    for seg in segments:
        for d in seg.detections:
            value = seg.text[d.start : d.end].strip()
            if len(value) >= MIN_PROPAGATED_LEN:
                known.setdefault(value, (d.entity_type, d.score))
                detected_count[value] = detected_count.get(value, 0) + 1
    if not known:
        return 0
    values = sorted(known, key=len, reverse=True)
    pattern = re.compile(r"(?<!\w)(" + "|".join(re.escape(v) for v in values) + r")(?!\w)")
    total = {v: 0 for v in values}
    for seg in segments:
        for m in pattern.finditer(seg.text):
            total[m.group(1)] += 1
    allowed = {v for v in values if detected_count[v] >= MIN_DETECTED_SHARE * total[v]}
    added = 0
    for seg in segments:
        taken = [(d.start, d.end) for d in seg.detections]
        for m in pattern.finditer(seg.text):
            value = m.group(1)
            if value not in allowed or any(m.start() < e and m.end() > s for s, e in taken):
                continue
            entity, score = known[value]
            seg.detections.append(
                text_service.Detection(
                    entity_type=entity,
                    start=m.start(),
                    end=m.end(),
                    score=score,
                    text=value,
                    explanation=text_service.Explanation(
                        recognizer="Powtórzenie w pliku",
                        original_score=score,
                        textual_explanation=(
                            "Ta sama wartość została wykryta w innym miejscu pliku."
                        ),
                    ),
                )
            )
            taken.append((m.start(), m.end()))
            added += 1
        seg.detections.sort(key=lambda d: d.start)
    return added


def review_changes(
    old: list[text_service.Detection], new: list[text_service.Detection]
) -> dict[str, int]:
    """Liczba zmienionych wykryć wg typu (dodane, usunięte, zaznaczone/odznaczone). Bez wartości.

    Zmiana typu lub zakresu liczy się jako usunięcie i dodanie.
    """

    def keys(detections: list[text_service.Detection]) -> dict[tuple[int, int, str], bool]:
        return {(d.start, d.end, d.entity_type): d.excluded for d in detections}

    before, after = keys(old), keys(new)
    counts: Counter[str] = Counter()
    for _, _, entity in before.keys() ^ after.keys():
        counts[entity] += 1
    for k in before.keys() & after.keys():
        if before[k] != after[k]:
            counts[k[2]] += 1
    return dict(counts)


def _read_retry(path: Path) -> str:
    """Odczyt stan.json; na Windows chwilowo zablokowany podczas zamiany pliku przez zapis."""
    for attempt in range(REPLACE_RETRIES):
        try:
            return path.read_text(encoding="utf-8")
        except PermissionError:
            if attempt == REPLACE_RETRIES - 1:
                raise
            time.sleep(0.02 * (attempt + 1))
    raise AssertionError("nieosiągalne")


class WorkspaceError(Exception):
    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


class UnreviewedDetectionsError(WorkspaceError):
    """Kontrola OCR przy eksporcie znalazła dane spoza przeglądu; eksport wstrzymany."""

    def __init__(self, count: int) -> None:
        super().__init__(
            f"Kontrola OCR przy eksporcie znalazła na stronach skanu bez redakcji "
            f"dane do sprawdzenia ({count}). Dodano je do przeglądu wykryć (oznaczone "
            f"„{RECOGNIZER}”) albo do uwag. Sprawdź je i wyeksportuj plik ponownie.",
            409,
        )
        self.count = count


class Workspace:
    def __init__(self, root: Path, retention_hours: int = 24) -> None:
        self.root = root
        self.retention = timedelta(hours=retention_hours)
        self.root.mkdir(parents=True, exist_ok=True)
        self._locks: dict[str, threading.Lock] = {}
        self._locks_guard = threading.Lock()

    # --- ścieżki i stan -------------------------------------------------------------
    def _dir(self, item_id: str) -> Path:
        if not item_id.isalnum():
            raise WorkspaceError("Niepoprawny identyfikator.", 404)
        return self.root / item_id

    def copy_path(self, item: WorkItem) -> Path:
        return self._dir(item.id) / f"{COPY_STEM}{item.extension}"

    def export_dir(self, item: WorkItem) -> Path:
        return self._dir(item.id) / EXPORT_DIR

    def lock(self, item_id: str) -> threading.Lock:
        with self._locks_guard:
            return self._locks.setdefault(item_id, threading.Lock())

    def save(self, item: WorkItem) -> None:
        item.updated_at = now()
        path = self._dir(item.id) / STATE_FILE
        tmp = path.with_suffix(".tmp")
        tmp.write_text(item.model_dump_json(), encoding="utf-8")
        # Windows: zamiana pliku otwartego właśnie do odczytu (np. równoległe GET) zwraca
        # „Access is denied”; czytelnik trzyma plik milisekundy, więc ponawiamy.
        for attempt in range(REPLACE_RETRIES):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if attempt == REPLACE_RETRIES - 1:
                    raise
                time.sleep(0.02 * (attempt + 1))

    def get(self, item_id: str, owner: str) -> WorkItem:
        path = self._dir(item_id) / STATE_FILE
        if not path.exists():
            raise WorkspaceError(
                "Nie znaleziono pliku roboczego (mógł zostać usunięty po czasie przechowywania).",
                404,
            )
        item = WorkItem.model_validate(json.loads(_read_retry(path)))
        if item.owner != owner:
            raise WorkspaceError("Nie znaleziono pliku roboczego.", 404)
        return item

    def summary(self, item: WorkItem) -> WorkItemSummary:
        return WorkItemSummary.of(item, self.expires_at(item))

    def expires_at(self, item: WorkItem) -> datetime:
        return item.updated_at + self.retention

    def list_items(self, owner: str) -> list[WorkItem]:
        items = []
        for state in self.root.glob(f"*/{STATE_FILE}"):
            try:
                item = WorkItem.model_validate(json.loads(state.read_text(encoding="utf-8")))
            except (OSError, ValueError):
                continue
            if item.owner == owner:
                items.append(item)
        return sorted(items, key=lambda i: i.updated_at, reverse=True)

    def delete(self, item_id: str, owner: str) -> None:
        self.get(item_id, owner)
        files.remove_tree(self._dir(item_id))

    def cleanup_expired(self) -> int:
        """Usuwa pliki robocze nieużywane dłużej niż czas przechowywania."""
        removed = 0
        limit = now() - self.retention
        for state in self.root.glob(f"*/{STATE_FILE}"):
            try:
                item = WorkItem.model_validate(json.loads(state.read_text(encoding="utf-8")))
            except (OSError, ValueError):
                continue
            if item.updated_at < limit:
                files.remove_tree(state.parent)
                removed += 1
        for folder in self.root.iterdir():  # wyniki wsadowe (bez stan.json)
            if folder.is_dir() and not (folder / STATE_FILE).exists():
                modified = datetime.fromtimestamp(folder.stat().st_mtime, tz=limit.tzinfo)
                if modified < limit:
                    files.remove_tree(folder)
                    removed += 1
        return removed

    # --- tworzenie ------------------------------------------------------------------
    def _new_item(self, filename: str, owner: str, source_path: Path | None) -> WorkItem:
        handler_for(filename)  # odrzuca nieobsługiwane formaty od razu
        item_id = uuid.uuid4().hex
        self._dir(item_id).mkdir(mode=0o700)
        return WorkItem(
            id=item_id,
            owner=owner,
            filename=Path(filename).name,
            extension=Path(filename).suffix.lower(),
            size=0,
            sha256="",
            source_path=str(source_path) if source_path else None,
        )

    def create_from_bytes(self, filename: str, data: bytes, owner: str) -> WorkItem:
        item = self._new_item(filename, owner, None)
        copy = self.copy_path(item)
        with copy.open("xb") as f:
            f.write(data)
        files.make_read_only(copy)
        return self._finish_create(item)

    def create_from_path(self, source: Path, owner: str) -> WorkItem:
        """Tryb stanowiskowy: oryginał z dysku użytkownika, czytany wyłącznie do odczytu."""
        if not source.is_file():
            raise WorkspaceError("Plik nie istnieje.", 404)
        item = self._new_item(source.name, owner, source)
        files.copy_read_only(source, self.copy_path(item))
        if files.sha256_of(source) != files.sha256_of(self.copy_path(item)):
            files.remove_tree(self._dir(item.id))
            raise WorkspaceError("Plik zmienił się podczas kopiowania. Spróbuj ponownie.", 409)
        return self._finish_create(item)

    def _finish_create(self, item: WorkItem) -> WorkItem:
        copy = self.copy_path(item)
        item.size = copy.stat().st_size
        item.sha256 = files.sha256_of(copy)
        try:
            handler = handler_for(copy)
            segments = handler.extract(copy)
            item.warnings = handler.warnings(copy)
        except Exception as exc:
            files.remove_tree(self._dir(item.id))
            raise WorkspaceError(f"Nie udało się odczytać pliku: {public_message(exc)}") from exc
        item.segments = [SegmentState(id=s.id, location=s.location, text=s.text) for s in segments]
        self.save(item)
        return item

    # --- analiza i przegląd ---------------------------------------------------------
    def analyze(
        self,
        item_id: str,
        owner: str,
        analyzer: AnalyzerEngine,
        profile: ProfileData,
        profile_id: int | None,
        progress: Callable[[int, int], None] | None = None,
    ) -> WorkItem:
        with self.lock(item_id):
            item = self.get(item_id, owner)
            item.status, item.profile_id, item.error = "analyzing", profile_id, None
            self.save(item)
        try:
            total = len(item.segments)
            for i, segment in enumerate(item.segments):
                segment.detections = text_service.analyze(analyzer, segment.text, profile)
                if progress:
                    progress(i + 1, total)
        except Exception as exc:
            item.status, item.error = "error", str(exc)
            with self.lock(item_id):
                self.save(item)
            raise
        propagate_detections(item.segments)
        item.status = "review"
        with self.lock(item_id):
            self.save(item)
        return item

    def set_detections(
        self, item_id: str, owner: str, segment_id: str, detections: list[text_service.Detection]
    ) -> WorkItem:
        with self.lock(item_id):
            item = self.get(item_id, owner)
            segment = next((s for s in item.segments if s.id == segment_id), None)
            if segment is None:
                raise WorkspaceError("Nie znaleziono fragmentu dokumentu.", 404)
            for d in detections:
                if d.end > len(segment.text) or d.start >= d.end:
                    raise WorkspaceError("Zakres wykrycia wykracza poza fragment.", 422)
                d.text = segment.text[d.start : d.end]
            segment.detections = detections
            self.save(item)
            return item

    def set_review(
        self,
        item_id: str,
        owner: str,
        action: ManualAction,
        segments: dict[str, list[text_service.Detection]],
        regions: list[Region] | None = None,
        user: str | None = None,
    ) -> tuple[WorkItem, dict[str, int]]:
        """Zapis ręcznych zmian przeglądu: wykrycia wielu fragmentów naraz i prostokąty.

        Zwraca plik roboczy i liczby zmian wg typu (do dziennika audytu). Wpis o zmianie
        (kto, co, kiedy, liczby) trafia też do stan.json; wartości danych nie są zapisywane.
        """
        with self.lock(item_id):
            item = self.get(item_id, owner)
            by_id = {s.id: s for s in item.segments}
            counts: dict[str, int] = {}
            for segment_id, detections in segments.items():
                segment = by_id.get(segment_id)
                if segment is None:
                    raise WorkspaceError("Nie znaleziono fragmentu dokumentu.", 404)
                for d in detections:
                    if d.end > len(segment.text) or d.start >= d.end:
                        raise WorkspaceError("Zakres wykrycia wykracza poza fragment.", 422)
                    d.text = segment.text[d.start : d.end]
                for entity, n in review_changes(segment.detections, detections).items():
                    counts[entity] = counts.get(entity, 0) + n
                segment.detections = sorted(detections, key=lambda d: (d.start, d.end))
            if regions is not None:
                if regions and not handler_for(self.copy_path(item)).pages(self.copy_path(item)):
                    raise WorkspaceError("Prostokąty można zaznaczać tylko w PDF i obrazach.", 422)
                old = {r.model_dump_json() for r in item.regions}
                new = {r.model_dump_json() for r in regions}
                if old ^ new:
                    counts["MANUAL_AREA"] = len(old ^ new)
                item.regions = regions
            item.manual_log.append(ManualChange(user=user or owner, action=action, counts=counts))
            self.save(item)
            return item, counts

    def pages(self, item: WorkItem) -> list[PageView]:
        copy = self.copy_path(item)
        return handler_for(copy).pages(copy)

    def page_image(self, item: WorkItem, index: int, max_px: int = 1400) -> bytes:
        copy = self.copy_path(item)
        return handler_for(copy).render_page(copy, index, max_px)

    def preview_image(self, item: WorkItem, index: int, max_px: int = 1400) -> bytes:
        """Podgląd wyniku strony/klatki: zaznaczone wykrycia i prostokąty zamalowane.

        Nic nie zapisuje (ani eksportu, ani pliku pośredniego); oryginał i kopia robocza
        są tylko czytane.
        """
        copy = self.copy_path(item)
        handler = handler_for(copy)
        segment_id = next((p.segment_id for p in handler.pages(copy) if p.index == index), None)
        spans: list[Span] = []
        for segment in item.segments:
            if segment.id == segment_id:
                spans = _spans(text_service.active(segment.detections), [])
        boxes: list[Box] = [(r.x0, r.y0, r.x1, r.y1) for r in item.regions if r.page == index]
        return handler.render_redacted(copy, index, spans, boxes, max_px)

    def set_included(
        self, item_id: str, owner: str, included: bool, entity_types: list[str] | None = None
    ) -> WorkItem:
        """Zaznacza lub odznacza naraz wszystkie wykrycia (opcjonalnie tylko podanych typów)."""
        with self.lock(item_id):
            item = self.get(item_id, owner)
            for segment in item.segments:
                for d in segment.detections:
                    if entity_types is None or d.entity_type in entity_types:
                        d.excluded = not included
            self.save(item)
            return item

    # --- eksport --------------------------------------------------------------------
    def export(
        self,
        item_id: str,
        owner: str,
        anonymizer: AnonymizerEngine,
        profile: ProfileData,
        encryption_key: str | None = None,
        target_dir: Path | None = None,
        note: list[str] | None = None,
        *,
        analyzer: AnalyzerEngine,
        options: MaskingOptions | None = None,
    ) -> tuple[WorkItem, ExportInfo, Path]:
        """analyzer: kontrola warstwy OCR dodanej do stron skanu bez redakcji.

        options: sposób anonimizacji. „Czarne zacienienie” zastępuje zaznaczone wykrycia
        spacjami niełamiącymi na czarnym tle zamiast operatorów profilu (poza typami
        z operatorem „keep”); mapowanie zacienionych wartości zostaje w stanie pliku roboczego.
        """
        item = self.get(item_id, owner)
        copy = self.copy_path(item)
        handler = handler_for(copy)
        options = options or MaskingOptions()
        blackout = options.style == "blackout"
        masking_map = MaskingMap(export="", block_length=options.block_length)

        replacements: dict[str, str] = {}
        spans: dict[str, list[Span]] = {}
        protected: set[str] = set()
        keep_types = {e for e, op in profile.operators.items() if op.type == "keep"}
        default_keep = profile.default_operator.type == "keep"

        def encrypted(entity: str) -> bool:
            op = profile.operators.get(entity, profile.default_operator)
            return op.type == "encrypt"

        def kept(entity: str) -> bool:
            return entity in keep_types or (default_keep and entity not in profile.operators)

        # Obrazy i PDF: obszary typów z operatorem „encrypt” da się przywrócić kluczem
        # (plik szyfrogramu obok eksportu); pozostałe są zakryte nieodwracalnie.
        # Zacienienie nie używa operatorów, więc nie ma czego przywracać kluczem.
        reversible = (
            not blackout
            and isinstance(handler, (ImageHandler, PdfHandler))
            and bool(encryption_key)
        )
        rev_spans: dict[str, list[Span]] = {}
        cov_spans: dict[str, list[Span]] = {}
        for segment in item.segments:
            # tylko wykrycia zaznaczone w przeglądzie (z ręcznymi dodatkami)
            selected = text_service.active(segment.detections)
            if not selected:
                continue
            for d in selected:
                if not kept(d.entity_type):
                    protected.add(segment.text[d.start : d.end])
            if blackout:
                hidden = [d for d in selected if not kept(d.entity_type)]
                if hidden:
                    new_text, seg_spans, entries = masking.blackout(
                        segment.text, hidden, options.block_length
                    )
                    replacements[segment.id] = new_text
                    spans[segment.id] = seg_spans
                    masking_map.segments[segment.id] = entries
                continue
            try:
                result = text_service.anonymize(
                    anonymizer, segment.text, selected, profile, encryption_key
                )
            except ValueError as exc:
                raise WorkspaceError(str(exc), 422) from exc
            replacements[segment.id] = result.text
            spans[segment.id] = _spans(selected, result.items)
            if reversible:
                # Zakres złożony z kilku wykryć jest odwracalny tylko, gdy wszystkie są
                # zaszyfrowane; inaczej zostaje zakryty (z tym samym tekstem co w eksporcie).
                for a, b, label in spans[segment.id]:
                    inside = [d for d in selected if a <= d.start and d.end <= b]
                    rev = all(encrypted(d.entity_type) for d in inside)
                    side = rev_spans if rev else cov_spans
                    side.setdefault(segment.id, []).append((a, b, label))

        name = files.export_name(item.filename)
        suffix = handler.export_suffix(copy)
        if suffix:
            name = str(Path(name).with_suffix(suffix))

        regions: dict[int, list[Box]] = {}
        rev_regions: dict[int, list[Box]] = {}
        cov_regions: dict[int, list[Box]] = {}
        for r in item.regions:
            box = (r.x0, r.y0, r.x1, r.y1)
            regions.setdefault(r.page, []).append(box)
            target = rev_regions if encrypted(r.entity_type) else cov_regions
            target.setdefault(r.page, []).append(box)
        sealed = reversible and (any(rev_spans.values()) or any(rev_regions.values()))

        def write(local: Path) -> set[str]:
            layers = handler.write_spans(
                copy, local, replacements, spans, regions, blackout=blackout
            )
            found = self._review_ocr_layers(item, layers, analyzer, profile) if layers else 0
            if found:
                local.unlink(missing_ok=True)  # nie wydajemy eksportu z nieprzejrzanym tekstem
                raise UnreviewedDetectionsError(found)
            return protected

        def seal(local: Path) -> list[Path]:
            """Plik szyfrogramu dla gotowego eksportu (już z przypisem)."""
            if not (sealed and encryption_key and isinstance(handler, (ImageHandler, PdfHandler))):
                return []
            data = handler.seal_reversible(
                copy, local, rev_spans, rev_regions, cov_spans, cov_regions, encryption_key
            )
            sidecar = files.unique_path(local.parent, sidecar_name(local.name))
            with sidecar.open("xb") as f:
                f.write(data)
            return [sidecar]

        return self._export_with(
            item,
            name,
            write,
            target_dir,
            note,
            seal,
            style=options.style,
            masking_map=masking_map if blackout else None,
        )

    def _review_ocr_layers(
        self,
        item: WorkItem,
        layers: dict[str, str],
        analyzer: AnalyzerEngine,
        profile: ProfileData,
    ) -> int:
        """Dopisuje do przeglądu wykrycia z warstwy OCR stron bez redakcji.

        Zwraca liczbę nowych wykryć i uwag; > 0 oznacza, że eksport trzeba wstrzymać.
        """
        result = check_layers(item.segments, layers, analyzer, profile)
        if not result.count:
            return 0
        with self.lock(item.id):
            fresh = self.get(item.id, item.owner)
            new_notes = [w for w in result.unplaced if w not in fresh.warnings]
            for segment in fresh.segments:
                segment.detections += result.added.get(segment.id, [])
                segment.detections.sort(key=lambda d: d.start)
            fresh.warnings += new_notes
            self.save(fresh)
        # Uwaga już znana z poprzedniego eksportu: użytkownik ją widział, nie blokujemy.
        return sum(len(v) for v in result.added.values()) + len(new_notes)

    def export_with(
        self,
        item_id: str,
        owner: str,
        write: Callable[[Path, Path], set[str]],
        target_dir: Path | None = None,
        note: list[str] | None = None,
    ) -> tuple[WorkItem, ExportInfo, Path]:
        """Eksport przygotowany przez inny moduł (np. dane tabelaryczne).

        ``write(kopia, wynik)`` zapisuje wynik i zwraca wartości, które nie mogą w nim zostać.
        """
        item = self.get(item_id, owner)
        copy = self.copy_path(item)
        return self._export_with(
            item,
            files.export_name(item.filename),
            lambda local: write(copy, local),
            target_dir,
            note,
        )

    def _export_with(
        self,
        item: WorkItem,
        name: str,
        write: Callable[[Path], set[str]],
        target_dir: Path | None,
        note: list[str] | None,
        seal: Callable[[Path], list[Path]] | None = None,
        *,
        style: masking.ExportStyle = "labels",
        masking_map: MaskingMap | None = None,
    ) -> tuple[WorkItem, ExportInfo, Path]:
        """seal(eksport): pliki dopisywane obok gotowego eksportu (szyfrogram obrazu, PDF).

        masking_map: mapowanie zacienienia zapisywane w stan.json (nie w eksporcie).
        """
        copy = self.copy_path(item)
        handler = handler_for(copy)
        out_dir = self.export_dir(item)
        out_dir.mkdir(exist_ok=True)
        local = files.unique_path(out_dir, name)
        protected = write(local)

        note_path: Path | None = None
        if note and not handler.append_note(local, note):
            note_path = files.unique_path(out_dir, note_file_name(item.filename))
            with note_path.open("x", encoding="utf-8-sig", newline="") as f:
                f.write("\r\n".join(note) + "\r\n")

        extras = seal(local) if seal else []

        saved_to: Path | None = None
        if target_dir is not None:
            saved_to = self._copy_to_user_folder(item, local, target_dir, name)
            if note_path is not None:
                self._copy_to_user_folder(item, note_path, target_dir, note_path.name)
            for extra in extras:  # nazwa wg zapisanego eksportu, np. „… (2)_szyfrogram”
                self._copy_to_user_folder(item, extra, target_dir, sidecar_name(saved_to.name))

        # Weryfikacja: oryginał nietknięty, w eksporcie nie zostały wykryte wartości.
        original_ok = files.sha256_of(copy) == item.sha256
        if item.source_path and Path(item.source_path).exists():
            original_ok = original_ok and files.sha256_of(Path(item.source_path)) == item.sha256
        exported_text = handler.all_text(local)
        note_text = "\n".join(note or [])
        for line in note or []:  # przypis sprawdzamy osobno (np. nazwisko urzędnika)
            exported_text = exported_text.replace(line, "")
        leaked = sum(1 for value in protected if value.strip() and value in exported_text)
        note_values = sum(1 for value in protected if value.strip() and value in note_text)

        info = ExportInfo(
            filename=local.name,
            created_at=now(),
            saved_to=str(saved_to) if saved_to else None,
            original_unchanged=original_ok,
            leaked_values=leaked,
            note_added=bool(note),
            note_file=note_path.name if note_path else None,
            key_file=extras[0].name if extras else None,
            note_values=note_values,
            style=style,
        )
        with self.lock(item.id):
            fresh = self.get(item.id, item.owner)
            fresh.exports.append(info)
            if masking_map is not None:
                masking_map.export = local.name
                fresh.masking_maps.append(masking_map)
            self.save(fresh)
        return fresh, info, local

    def _copy_to_user_folder(
        self, item: WorkItem, local: Path, target_dir: Path, name: str
    ) -> Path:
        if not target_dir.is_dir():
            raise WorkspaceError("Wybrany folder nie istnieje.", 422)
        if files.same_or_inside(target_dir, self.root):
            raise WorkspaceError("Nie można zapisać eksportu w katalogu roboczym aplikacji.", 422)
        target = files.unique_path(target_dir, name)
        if item.source_path and files.is_same_file(target, Path(item.source_path)):
            raise WorkspaceError("Eksport nie może zastąpić oryginału.", 409)
        with local.open("rb") as src, target.open("xb") as dst:  # „x”: nigdy nie nadpisuje
            dst.write(src.read())
        return target

    def export_file(self, item_id: str, owner: str, filename: str) -> Path:
        item = self.get(item_id, owner)
        path = self.export_dir(item) / Path(filename).name
        if not path.is_file():
            raise WorkspaceError("Nie znaleziono pliku eksportu.", 404)
        return path

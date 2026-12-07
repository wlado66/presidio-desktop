"""Przetwarzanie wsadowe: wiele plików, ten sam profil, wyniki w osobnym folderze lub ZIP."""

from __future__ import annotations

import csv
import io
import uuid
import zipfile
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

from presidio_analyzer import AnalyzerEngine
from presidio_anonymizer import AnonymizerEngine

from app.core.safe_errors import public_message
from app.documents.registry import SUPPORTED_EXTENSIONS
from app.jobs.queue import JobContext
from app.profiles.schemas import ProfileData
from app.workspace import files
from app.workspace.masking import MaskingOptions
from app.workspace.service import UnreviewedDetectionsError, Workspace, WorkspaceError

REPORT_NAME = "raport_anonimizacji.csv"
ZIP_NAME = "wyniki_anonimizacji.zip"
BATCH_PREFIX = "wsad"
OWNER_FILE = "wlasciciel.txt"


def list_folder(source_dir: Path) -> list[Path]:
    if not source_dir.is_dir():
        raise WorkspaceError("Folder źródłowy nie istnieje.", 422)
    return sorted(
        p for p in source_dir.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
    )


def validate_target(target_dir: Path, source_dir: Path | None, workspace: Workspace) -> None:
    if not target_dir.is_dir():
        raise WorkspaceError("Folder wyjściowy nie istnieje.", 422)
    if source_dir is not None and files.same_or_inside(target_dir, source_dir):
        raise WorkspaceError(
            "Folder wyjściowy nie może być folderem źródłowym ani jego podfolderem.", 422
        )
    if files.same_or_inside(target_dir, workspace.root):
        raise WorkspaceError("Nie można zapisać wyników w katalogu roboczym aplikacji.", 422)


def run_batch(
    ctx: JobContext,
    *,
    workspace: Workspace,
    owner: str,
    analyzer: AnalyzerEngine,
    anonymizer: AnonymizerEngine,
    profile: ProfileData,
    profile_id: int | None,
    item_ids: list[str],
    source_paths: list[Path],
    target_dir: Path | None,
    encryption_key: str | None,
    note: list[str] | None = None,
    options: MaskingOptions | None = None,
    on_file: Callable[[str, dict[str, int], bool], None] | None = None,
) -> dict[str, Any]:
    """on_file(nazwa, liczby wykryć wg typu, sukces) – np. wpis do dziennika audytu."""
    total = len(item_ids) + len(source_paths)
    rows: list[dict[str, Any]] = []
    exported: list[Path] = []
    done = 0
    ctx.progress(0, total)

    def process(get_item: Any, label: str) -> None:
        nonlocal done
        row: dict[str, Any] = {
            "plik": label,
            "status": "błąd",
            "kod": "error",
            "wykrycia": 0,
            "typy": "",
            "eksport": "",
            "oryginał_bez_zmian": "",
            "pozostałe_wartości": "",
            "uwagi": "",
        }
        try:
            item = get_item()
            row["plik"] = item.filename
            # Plik już przejrzany tym samym profilem: zachowujemy wybór z przeglądu
            # (odznaczone wykrycia i ręczne dodatki) zamiast analizować od nowa.
            if not (item.status == "review" and item.profile_id == profile_id):
                item = workspace.analyze(item.id, owner, analyzer, profile, profile_id)
            row["uwagi"] = " | ".join(item.warnings)
            counts = Counter(
                d.entity_type for s in item.segments for d in s.detections if not d.excluded
            )
            _, info, local = workspace.export(
                item.id,
                owner,
                anonymizer,
                profile,
                encryption_key,
                target_dir,
                note,
                analyzer=analyzer,
                options=options,
            )
            exported.append(local)
            if info.note_file:
                exported.append(local.with_name(info.note_file))
            if info.key_file:
                exported.append(local.with_name(info.key_file))
            clean = info.original_unchanged and info.leaked_values == 0 and not item.warnings
            row.update(
                status="bez uwag" if clean else "do sprawdzenia",
                kod="ok" if clean else "check",
                wykrycia=sum(counts.values()),
                typy=", ".join(f"{k}: {v}" for k, v in sorted(counts.items())),
                eksport=info.saved_to or info.filename,
                oryginał_bez_zmian="tak" if info.original_unchanged else "NIE",
                pozostałe_wartości=info.leaked_values,
            )
            if on_file:
                on_file(item.filename, dict(counts), True)
        except UnreviewedDetectionsError as exc:
            # Bez eksportu: plik zostaje w plikach roboczych z nowymi wykryciami do przeglądu.
            row.update(
                status=f"do sprawdzenia (bez eksportu): {exc} Plik jest na ekranie Dokumenty.",
                kod="check",
            )
            if on_file:
                on_file(row["plik"], {}, False)
        except Exception as exc:  # noqa: BLE001 – błąd jednego pliku nie przerywa całości
            row["status"] = f"błąd: {public_message(exc)}"  # raport CSV: bez treści
            if on_file:
                on_file(row["plik"], {}, False)
        rows.append(row)
        done += 1
        ctx.progress(done, total)

    for item_id in item_ids:
        process(lambda item_id=item_id: workspace.get(item_id, owner), item_id)
    for path in source_paths:
        process(lambda path=path: workspace.create_from_path(path, owner), path.name)

    report = _report_csv(rows)
    batch_dir = workspace.root / f"{BATCH_PREFIX}{uuid.uuid4().hex}"
    batch_dir.mkdir(mode=0o700)
    (batch_dir / OWNER_FILE).write_text(owner, encoding="utf-8")
    result: dict[str, Any] = {
        "files": total,
        "ok": sum(1 for r in rows if r["kod"] == "ok"),
        "rows": rows,
        "batch": batch_dir.name,
    }
    if target_dir is not None:
        report_path = files.unique_path(target_dir, REPORT_NAME)
        with report_path.open("x", encoding="utf-8-sig", newline="") as f:
            f.write(report)
        result["report_path"] = str(report_path)
        result["target_dir"] = str(target_dir)
    else:
        with zipfile.ZipFile(batch_dir / ZIP_NAME, "w", zipfile.ZIP_DEFLATED) as z:
            used: set[str] = set()
            for path in exported:
                name, n = path.name, 2
                while name in used:
                    name = f"{Path(path.name).stem} ({n}){path.suffix}"
                    n += 1
                used.add(name)
                z.write(path, name)
            z.writestr(REPORT_NAME, "﻿" + report)
        result["zip"] = ZIP_NAME
    return result


def _report_csv(rows: list[dict[str, Any]]) -> str:
    buf = io.StringIO()
    fields = [
        "plik",
        "status",
        "wykrycia",
        "typy",
        "eksport",
        "oryginał_bez_zmian",
        "pozostałe_wartości",
        "uwagi",
    ]
    writer = csv.DictWriter(buf, fieldnames=fields, delimiter=";", extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


def batch_zip(workspace: Workspace, batch: str, owner: str) -> Path:
    if not (batch.startswith(BATCH_PREFIX) and batch[len(BATCH_PREFIX) :].isalnum()):
        raise WorkspaceError("Nie znaleziono wyników.", 404)
    path = workspace.root / batch / ZIP_NAME
    owner_file = workspace.root / batch / OWNER_FILE
    if not owner_file.is_file() or owner_file.read_text(encoding="utf-8") != owner:
        raise WorkspaceError("Nie znaleziono wyników.", 404)
    if not path.is_file():
        raise WorkspaceError("Nie znaleziono wyników.", 404)
    return path

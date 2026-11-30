"""Dane tabelaryczne: wykrycie kolumn, mapowanie kolumna → operator, podgląd, eksport.

Plik wczytuje się przez ``/api/documents/upload`` lub ``/api/documents/open-path`` (ten sam
model oryginał / plik roboczy / eksport); tutaj działamy na pliku roboczym CSV lub XLSX.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.api.documents import (
    EnginesDep,
    ExportResponse,
    OwnerDep,
    SessionDep,
    _err,
    _jobs,
    _note,
    _profile,
    _station_only,
    _ws,
)
from app.audit import service as audit
from app.documents.footnote import NoteOptions
from app.jobs.queue import JobOut
from app.tables import service
from app.tables.models import PREVIEW_ROWS, ColumnRule, PhraseRule, TablesState
from app.tables.service import TableError
from app.workspace.models import ManualAction, ManualChange, WorkItem
from app.workspace.service import Workspace, WorkspaceError

router = APIRouter(prefix="/api/tables", tags=["tables"])


class TablesAnalyzeRequest(BaseModel):
    profile_id: int


class RulesRequest(BaseModel):
    rules: list[ColumnRule]


class PreviewRequest(BaseModel):
    rules: list[ColumnRule]
    phrases: list[PhraseRule] = []
    encryption_key: str | None = None


class PhrasesRequest(BaseModel):
    """Ręczne frazy z podglądu tabeli (pełna lista po zmianie) i rodzaj zmiany do dziennika."""

    action: ManualAction
    phrases: list[PhraseRule]


class TablePreview(BaseModel):
    index: int
    rows: list[list[str]]


class PreviewResponse(BaseModel):
    tables: list[TablePreview]


class TablesExportRequest(BaseModel):
    rules: list[ColumnRule] = []
    phrases: list[PhraseRule] | None = None  # None = frazy zapisane w pliku roboczym
    encryption_key: str | None = None
    target_dir: str | None = None
    note: NoteOptions | None = None


class TablesView(BaseModel):
    item_id: str
    filename: str
    state: TablesState | None


def _table_item(ws: Workspace, item_id: str, owner: str) -> WorkItem:
    item = ws.get(item_id, owner)
    if item.extension not in service.TABLE_EXTENSIONS:
        raise WorkspaceError("Dane tabelaryczne: obsługiwane są pliki CSV i XLSX.", 415)
    return item


def _http(exc: WorkspaceError | TableError) -> HTTPException:
    if isinstance(exc, TableError):
        return HTTPException(exc.status, detail=str(exc))
    return _err(exc)


@router.get("/{item_id}", response_model=TablesView)
def get_tables(item_id: str, request: Request, owner: OwnerDep) -> TablesView:
    try:
        item = _table_item(_ws(request), item_id, owner)
    except WorkspaceError as exc:
        raise _http(exc) from exc
    return TablesView(item_id=item.id, filename=item.filename, state=item.tables)


@router.post("/{item_id}/analyze", response_model=JobOut, status_code=202)
def analyze_tables(
    item_id: str,
    req: TablesAnalyzeRequest,
    request: Request,
    owner: OwnerDep,
    engines: EnginesDep,
    session: SessionDep,
) -> JobOut:
    ws, analyzer = _ws(request), engines[0]
    profile = _profile(session, req.profile_id)
    try:
        _table_item(ws, item_id, owner)
    except WorkspaceError as exc:
        raise _http(exc) from exc

    sm = request.app.state.db.sessionmaker

    def job(ctx):  # type: ignore[no-untyped-def]
        item = ws.get(item_id, owner)
        tables = service.read_tables(ws.copy_path(item))
        infos = []
        for i, table in enumerate(tables):
            infos.append(service.analyze_table(analyzer, table, profile))
            ctx.progress(i + 1, len(tables))
        state = TablesState(
            profile_id=req.profile_id, tables=infos, rules=service.default_rules(infos, profile)
        )
        with ws.lock(item_id):
            fresh = ws.get(item_id, owner)
            fresh.tables = state
            ws.save(fresh)
        counts = audit.count_types(c.entity for t in infos for c in t.columns if c.entity)
        audit.record(sm, owner, "analyze_table", fresh.filename, counts)
        # Wynik zadania trafia do bazy: tylko liczby, bez wartości.
        return {"tables": len(infos), "columns": len(state.rules)}

    return _jobs(request).submit(owner, "analyze_tables", job, ref=item_id)


@router.put("/{item_id}/rules", response_model=TablesView)
def save_rules(item_id: str, req: RulesRequest, request: Request, owner: OwnerDep) -> TablesView:
    ws = _ws(request)
    try:
        with ws.lock(item_id):
            item = _table_item(ws, item_id, owner)
            if item.tables is None:
                raise WorkspaceError("Najpierw wykryj kolumny z danymi osobowymi.", 409)
            service.validate_rules(req.rules, item.tables.tables)
            item.tables.rules = req.rules
            ws.save(item)
    except (WorkspaceError, TableError) as exc:
        raise _http(exc) from exc
    return TablesView(item_id=item.id, filename=item.filename, state=item.tables)


@router.put("/{item_id}/phrases", response_model=TablesView)
def save_phrases(
    item_id: str, req: PhrasesRequest, request: Request, owner: OwnerDep
) -> TablesView:
    """Zapis ręcznych fraz w pliku roboczym + wpis w dzienniku (typy i liczby, bez treści)."""
    ws = _ws(request)
    try:
        with ws.lock(item_id):
            item = _table_item(ws, item_id, owner)
            if item.tables is None:
                raise WorkspaceError("Najpierw wykryj kolumny z danymi osobowymi.", 409)
            before = {(p.text, p.entity) for p in item.tables.phrases}
            after = {(p.text, p.entity) for p in req.phrases}
            counts = audit.count_types(entity for _, entity in before ^ after)
            item.tables.phrases = req.phrases
            item.manual_log.append(ManualChange(user=owner, action=req.action, counts=counts))
            ws.save(item)
    except (WorkspaceError, TableError) as exc:
        raise _http(exc) from exc
    audit.record(
        request.app.state.db.sessionmaker, owner, f"manual_{req.action}", item.filename, counts
    )
    return TablesView(item_id=item.id, filename=item.filename, state=item.tables)


@router.post("/{item_id}/preview", response_model=PreviewResponse)
def preview(
    item_id: str, req: PreviewRequest, request: Request, owner: OwnerDep
) -> PreviewResponse:
    ws = _ws(request)
    try:
        item = _table_item(ws, item_id, owner)
        tables = service.read_tables(ws.copy_path(item))
        service.validate_rules(req.rules, tables)
        return PreviewResponse(
            tables=[
                TablePreview(
                    index=t.index,
                    rows=service.anonymize_rows(
                        t, req.rules, req.encryption_key, PREVIEW_ROWS, req.phrases
                    ),
                )
                for t in tables
            ]
        )
    except (WorkspaceError, TableError) as exc:
        raise _http(exc) from exc


@router.post("/{item_id}/export", response_model=ExportResponse)
def export_tables(
    item_id: str, req: TablesExportRequest, request: Request, owner: OwnerDep
) -> ExportResponse:
    ws = _ws(request)
    if req.target_dir:
        _station_only(request)
    note = _note(req.note)
    try:
        item = _table_item(ws, item_id, owner)
        phrases = req.phrases
        if phrases is None:
            phrases = item.tables.phrases if item.tables else []
        if not req.rules and not [p for p in phrases if p.operator.type != "keep"]:
            raise TableError(
                "Wybierz co najmniej jedną kolumnę albo fragment do anonimizacji.", 422
            )
        _, info, _ = ws.export_with(
            item_id,
            owner,
            lambda src, dst: service.write_tables(src, dst, req.rules, req.encryption_key, phrases),
            Path(req.target_dir) if req.target_dir else None,
            note,
        )
    except (WorkspaceError, TableError) as exc:
        raise _http(exc) from exc
    counts: dict[str, int] = {}
    for rule in req.rules:  # liczba anonimizowanych komórek wg typu
        if rule.operator.type != "keep" and item.tables:
            table = next((t for t in item.tables.tables if t.index == rule.table), None)
            filled = table.columns[rule.column].filled if table else 0
            counts[rule.entity] = counts.get(rule.entity, 0) + filled
    for phrase in phrases:  # ręczne frazy (liczba reguł, nie wystąpień)
        if phrase.operator.type != "keep":
            counts[phrase.entity] = counts.get(phrase.entity, 0) + 1
    audit.record(request.app.state.db.sessionmaker, owner, "export_table", item.filename, counts)
    return ExportResponse(
        export=info, download_url=f"/api/documents/{item_id}/exports/{info.filename}"
    )

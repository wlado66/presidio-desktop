"""Dokumenty: pliki robocze, analiza w tle, przegląd, eksport, przetwarzanie wsadowe."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response
from presidio_analyzer import AnalyzerEngine
from presidio_anonymizer import AnonymizerEngine
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_engines, get_owner, get_session
from app.audit import service as audit
from app.core.config import Mode, Settings
from app.documents import ocr
from app.documents.base import UnsupportedFormatError
from app.documents.footnote import NoteError, NoteOptions, render_note
from app.documents.registry import SUPPORTED_EXTENSIONS
from app.jobs.queue import JobOut, JobQueue
from app.profiles import service as profiles
from app.profiles.schemas import ProfileData
from app.text.service import Detection
from app.workspace import batch as batch_service
from app.workspace.masking import MaskingOptions
from app.workspace.models import ExportInfo, ManualAction, Region, WorkItem, WorkItemSummary
from app.workspace.service import Workspace, WorkspaceError

router = APIRouter(prefix="/api", tags=["documents"])
SessionDep = Annotated[Session, Depends(get_session)]
EnginesDep = Annotated[tuple[AnalyzerEngine, AnonymizerEngine], Depends(get_engines)]
OwnerDep = Annotated[str, Depends(get_owner)]


def _ws(request: Request) -> Workspace:
    ws: Workspace = request.app.state.workspace
    return ws


def _jobs(request: Request) -> JobQueue:
    q: JobQueue = request.app.state.jobs
    return q


def _settings(request: Request) -> Settings:
    s: Settings = request.app.state.settings
    return s


def _station_only(request: Request) -> None:
    if _settings(request).mode != Mode.STATION:
        raise HTTPException(
            403, detail="Dostęp do folderów na dysku jest tylko w trybie stanowiskowym."
        )


def _err(exc: WorkspaceError | UnsupportedFormatError) -> HTTPException:
    status = exc.status if isinstance(exc, WorkspaceError) else 415
    return HTTPException(status, detail=str(exc))


def _profile(session: Session, profile_id: int) -> ProfileData:
    try:
        return ProfileData.model_validate(profiles.get_profile(session, profile_id).data)
    except profiles.ProfileError as exc:
        raise HTTPException(exc.status, detail=str(exc)) from exc


class OpenPathRequest(BaseModel):
    path: str


class AnalyzeRequest(BaseModel):
    profile_id: int


class DetectionsUpdate(BaseModel):
    segment_id: str
    detections: list[Detection]


class ReviewUpdate(BaseModel):
    """Ręczne zmiany przeglądu: wykrycia zmienionych fragmentów i (opcjonalnie) prostokąty."""

    action: ManualAction
    segments: list[DetectionsUpdate] = []
    regions: list[Region] | None = None  # None = bez zmian


class PageBox(BaseModel):
    start: int
    end: int
    box: tuple[float, float, float, float]


class PageInfo(BaseModel):
    index: int
    label: str
    width: float
    height: float
    segment_id: str | None
    words: list[PageBox]


class SelectionUpdate(BaseModel):
    included: bool
    entity_types: list[str] | None = None  # None = wszystkie typy


class ExportRequest(BaseModel):
    encryption_key: str | None = None
    target_dir: str | None = None
    note: NoteOptions | None = None
    masking: MaskingOptions = MaskingOptions()  # sposób anonimizacji (etykiety/zacienienie)


class ExportResponse(BaseModel):
    export: ExportInfo
    download_url: str


class BatchRequest(BaseModel):
    profile_id: int
    item_ids: list[str] = []
    source_dir: str | None = None
    target_dir: str | None = None
    encryption_key: str | None = None
    note: NoteOptions | None = None
    masking: MaskingOptions = MaskingOptions()


def _note(opts: NoteOptions | None) -> list[str]:
    try:
        return render_note(opts)
    except NoteError as exc:
        raise HTTPException(422, detail=str(exc)) from exc


class DocumentsInfo(BaseModel):
    extensions: list[str]
    mode: Mode
    retention_hours: int
    max_upload_mb: int
    ocr_available: bool


@router.get("/documents/info", response_model=DocumentsInfo)
def documents_info(request: Request) -> DocumentsInfo:
    s = _settings(request)
    return DocumentsInfo(
        extensions=list(SUPPORTED_EXTENSIONS),
        mode=s.mode,
        retention_hours=s.retention_hours,
        max_upload_mb=s.max_upload_mb,
        ocr_available=ocr.available(),
    )


@router.get("/documents", response_model=list[WorkItemSummary])
def list_documents(request: Request, owner: OwnerDep) -> list[WorkItemSummary]:
    ws = _ws(request)
    return [ws.summary(i) for i in ws.list_items(owner)]


@router.post("/documents/upload", response_model=list[WorkItemSummary], status_code=201)
async def upload_documents(
    request: Request, files: list[UploadFile], owner: OwnerDep
) -> list[WorkItemSummary]:
    ws, limit = _ws(request), _settings(request).max_upload_mb * 1024 * 1024
    created = []
    for upload in files:
        data = await upload.read(limit + 1)
        if len(data) > limit:
            raise HTTPException(
                413, detail=f"Plik {upload.filename} jest większy niż {limit // 1024 // 1024} MB."
            )
        try:
            created.append(ws.summary(ws.create_from_bytes(upload.filename or "plik", data, owner)))
        except (WorkspaceError, UnsupportedFormatError) as exc:
            raise _err(exc) from exc
    return created


@router.post("/documents/open-path", response_model=WorkItemSummary, status_code=201)
def open_path(req: OpenPathRequest, request: Request, owner: OwnerDep) -> WorkItemSummary:
    _station_only(request)
    ws = _ws(request)
    try:
        return ws.summary(ws.create_from_path(Path(req.path), owner))
    except (WorkspaceError, UnsupportedFormatError) as exc:
        raise _err(exc) from exc


@router.get("/documents/{item_id}", response_model=WorkItem)
def get_document(item_id: str, request: Request, owner: OwnerDep) -> WorkItem:
    try:
        return _ws(request).get(item_id, owner)
    except WorkspaceError as exc:
        raise _err(exc) from exc


@router.delete("/documents/{item_id}", status_code=204)
def delete_document(item_id: str, request: Request, owner: OwnerDep) -> None:
    try:
        _ws(request).delete(item_id, owner)
    except WorkspaceError as exc:
        raise _err(exc) from exc


@router.post("/documents/{item_id}/analyze", response_model=JobOut, status_code=202)
def analyze_document(
    item_id: str,
    req: AnalyzeRequest,
    request: Request,
    owner: OwnerDep,
    engines: EnginesDep,
    session: SessionDep,
) -> JobOut:
    ws, analyzer = _ws(request), engines[0]
    profile = _profile(session, req.profile_id)
    try:
        ws.get(item_id, owner)
    except WorkspaceError as exc:
        raise _err(exc) from exc

    sm = request.app.state.db.sessionmaker

    def job(ctx):  # type: ignore[no-untyped-def]
        item = ws.analyze(item_id, owner, analyzer, profile, req.profile_id, ctx.progress)
        counts = audit.count_types(d.entity_type for s in item.segments for d in s.detections)
        audit.record(sm, owner, "analyze_document", item.filename, counts)
        return {"detections": sum(len(s.detections) for s in item.segments)}

    return _jobs(request).submit(owner, "analyze_document", job, ref=item_id)


@router.put("/documents/{item_id}/detections", response_model=WorkItemSummary)
def update_detections(
    item_id: str, req: DetectionsUpdate, request: Request, owner: OwnerDep
) -> WorkItemSummary:
    ws = _ws(request)
    try:
        return ws.summary(ws.set_detections(item_id, owner, req.segment_id, req.detections))
    except WorkspaceError as exc:
        raise _err(exc) from exc


@router.put("/documents/{item_id}/review", response_model=WorkItem)
def update_review(item_id: str, req: ReviewUpdate, request: Request, owner: OwnerDep) -> WorkItem:
    """Ręczne zmiany (dodanie, usunięcie, typ, zakres, prostokąty, cofnij/ponów) + dziennik."""
    try:
        item, counts = _ws(request).set_review(
            item_id,
            owner,
            req.action,
            {u.segment_id: u.detections for u in req.segments},
            req.regions,
        )
    except WorkspaceError as exc:
        raise _err(exc) from exc
    audit.record(
        request.app.state.db.sessionmaker, owner, f"manual_{req.action}", item.filename, counts
    )
    return item


@router.get("/documents/{item_id}/pages", response_model=list[PageInfo])
def document_pages(item_id: str, request: Request, owner: OwnerDep) -> list[PageInfo]:
    """Strony PDF/obrazu do zaznaczania prostokątów: słowa z ramkami (ułamki strony)."""
    ws = _ws(request)
    try:
        views = ws.pages(ws.get(item_id, owner))
    except (WorkspaceError, UnsupportedFormatError) as exc:
        raise _err(exc) from exc
    return [
        PageInfo(
            index=v.index,
            label=v.label,
            width=v.width,
            height=v.height,
            segment_id=v.segment_id,
            words=[PageBox(start=w.start, end=w.end, box=w.box) for w in v.words],
        )
        for v in views
    ]


@router.get("/documents/{item_id}/pages/{index}/image")
def document_page_image(item_id: str, index: int, request: Request, owner: OwnerDep) -> Response:
    """Obraz strony (PNG) z pliku roboczego; zawiera dane osobowe, więc bez zapisu w cache."""
    ws = _ws(request)
    try:
        png = ws.page_image(ws.get(item_id, owner), index)
    except (WorkspaceError, UnsupportedFormatError) as exc:
        raise _err(exc) from exc
    return Response(png, media_type="image/png", headers={"Cache-Control": "no-store"})


@router.get("/documents/{item_id}/pages/{index}/preview")
def document_page_preview(item_id: str, index: int, request: Request, owner: OwnerDep) -> Response:
    """Podgląd wyniku (PNG) z zamalowanymi wykryciami i prostokątami; bez zapisu eksportu."""
    ws = _ws(request)
    try:
        png = ws.preview_image(ws.get(item_id, owner), index)
    except (WorkspaceError, UnsupportedFormatError) as exc:
        raise _err(exc) from exc
    return Response(png, media_type="image/png", headers={"Cache-Control": "no-store"})


@router.put("/documents/{item_id}/selection", response_model=WorkItem)
def update_selection(
    item_id: str, req: SelectionUpdate, request: Request, owner: OwnerDep
) -> WorkItem:
    try:
        return _ws(request).set_included(item_id, owner, req.included, req.entity_types)
    except WorkspaceError as exc:
        raise _err(exc) from exc


@router.post("/documents/{item_id}/export", response_model=ExportResponse)
def export_document(
    item_id: str,
    req: ExportRequest,
    request: Request,
    owner: OwnerDep,
    engines: EnginesDep,
    session: SessionDep,
) -> ExportResponse:
    ws = _ws(request)
    if req.target_dir:
        _station_only(request)
    note = _note(req.note)
    try:
        item = ws.get(item_id, owner)
        if item.profile_id is None:
            raise WorkspaceError("Najpierw wykryj dane osobowe w tym pliku.", 409)
        profile = _profile(session, item.profile_id)
        _, info, _ = ws.export(
            item_id,
            owner,
            engines[1],
            profile,
            req.encryption_key,
            Path(req.target_dir) if req.target_dir else None,
            note,
            analyzer=engines[0],
            options=req.masking,
        )
    except (WorkspaceError, UnsupportedFormatError) as exc:
        raise _err(exc) from exc
    counts = audit.count_types(
        d.entity_type for s in item.segments for d in s.detections if not d.excluded
    )
    audit.record(
        request.app.state.db.sessionmaker,
        owner,
        "export_document",
        item.filename,
        counts,
        mode=req.masking.style,
    )
    return ExportResponse(
        export=info, download_url=f"/api/documents/{item_id}/exports/{info.filename}"
    )


@router.get("/documents/{item_id}/exports/{filename}")
def download_export(item_id: str, filename: str, request: Request, owner: OwnerDep) -> FileResponse:
    try:
        path = _ws(request).export_file(item_id, owner, filename)
    except WorkspaceError as exc:
        raise _err(exc) from exc
    return FileResponse(path, filename=path.name)


@router.get("/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: str, request: Request, owner: OwnerDep) -> JobOut:
    try:
        return _jobs(request).get(job_id, owner)
    except KeyError as exc:
        raise HTTPException(404, detail="Nie znaleziono zadania.") from exc


@router.post("/batch", response_model=JobOut, status_code=202)
def start_batch(
    req: BatchRequest, request: Request, owner: OwnerDep, engines: EnginesDep, session: SessionDep
) -> JobOut:
    ws = _ws(request)
    profile = _profile(session, req.profile_id)
    note = _note(req.note)
    if req.source_dir or req.target_dir:
        _station_only(request)
    try:
        source_dir = Path(req.source_dir) if req.source_dir else None
        target_dir = Path(req.target_dir) if req.target_dir else None
        source_paths = batch_service.list_folder(source_dir) if source_dir else []
        if target_dir is not None:
            batch_service.validate_target(target_dir, source_dir, ws)
        for item_id in req.item_ids:
            ws.get(item_id, owner)
    except WorkspaceError as exc:
        raise _err(exc) from exc
    if not source_paths and not req.item_ids:
        raise HTTPException(422, detail="Brak plików do przetworzenia.")

    def job(ctx):  # type: ignore[no-untyped-def]
        return batch_service.run_batch(
            ctx,
            workspace=ws,
            owner=owner,
            analyzer=engines[0],
            anonymizer=engines[1],
            profile=profile,
            profile_id=req.profile_id,
            item_ids=req.item_ids,
            source_paths=source_paths,
            target_dir=target_dir,
            encryption_key=req.encryption_key,
            note=note,
            options=req.masking,
            on_file=lambda name, counts, ok: audit.record(
                sm, owner, "batch", name, counts, ok, mode=req.masking.style
            ),
        )

    sm = request.app.state.db.sessionmaker
    return _jobs(request).submit(owner, "batch", job)


@router.get("/batch/{batch}/download")
def download_batch(batch: str, request: Request, owner: OwnerDep) -> FileResponse:
    try:
        path = batch_service.batch_zip(_ws(request), batch, owner)
    except WorkspaceError as exc:
        raise _err(exc) from exc
    return FileResponse(path, filename=path.name)

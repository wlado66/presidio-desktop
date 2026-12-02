"""Deanonimizacja tekstu i obrazów (odszyfrowanie danych zaszyfrowanych kluczem AES)."""

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.api.deps import get_owner, get_permissions, require_deanonymize
from app.api.text import MAX_TEXT
from app.audit import service as audit
from app.core.config import Mode, Settings
from app.deanonymize import service
from app.deanonymize.service import DeanonymizeError, DeanonymizeResult
from app.documents.image_files import ImageHandler, restore_image
from app.documents.image_reversible import ReversibleError
from app.workspace import files

router = APIRouter(prefix="/api", tags=["deanonymize"])


class DeanonymizeRequest(BaseModel):
    text: str = Field(max_length=MAX_TEXT)
    key: str = Field(min_length=1, max_length=64)


class Permissions(BaseModel):
    permissions: list[str]


@router.get("/permissions", response_model=Permissions)
def permissions(request: Request) -> Permissions:
    return Permissions(permissions=sorted(get_permissions(request)))


@router.post(
    "/deanonymize",
    response_model=DeanonymizeResult,
    dependencies=[Depends(require_deanonymize)],
)
def deanonymize(req: DeanonymizeRequest, request: Request) -> DeanonymizeResult:
    owner = get_owner(request)
    sm = request.app.state.db.sessionmaker
    try:
        result = service.deanonymize(req.text, req.key)
    except DeanonymizeError as exc:
        audit.record(sm, owner, "deanonymize", success=False)
        raise HTTPException(422, detail=str(exc)) from exc
    audit.record(sm, owner, "deanonymize", counts={"ENCRYPTED": len(result.items)})
    return result


class RestoredImage(BaseModel):
    filename: str
    saved_to: str
    restored: int


def restored_name(name: str) -> str:
    """„wniosek_zanonimizowany.png” → „wniosek_odszyfrowany.png”."""
    path = Path(Path(name).name)
    stem = path.stem.removesuffix("_zanonimizowany")
    return f"{stem}_odszyfrowany{path.suffix.lower()}"


@router.post(
    "/deanonymize/image",
    response_model=None,
    dependencies=[Depends(require_deanonymize)],
)
async def deanonymize_image(
    request: Request,
    image: UploadFile,
    data: UploadFile,
    key: Annotated[str, Form(min_length=1, max_length=64)],
    target_dir: Annotated[str | None, Form()] = None,
) -> Response | RestoredImage:
    """Przywraca na obrazie obszary zaszyfrowane przy eksporcie (plik `_szyfrogram.json`).

    Tryb stanowiskowy z `target_dir`: zapis nowego pliku w wybranym folderze (bez
    nadpisywania). Inaczej: plik w odpowiedzi do pobrania. Wynik nie jest zapisywany
    w aplikacji (zawiera dane osobowe).
    """
    settings: Settings = request.app.state.settings
    owner = get_owner(request)
    sm = request.app.state.db.sessionmaker
    name = Path(image.filename or "obraz.png").name
    suffix = Path(name).suffix.lower()
    if suffix not in ImageHandler.extensions:
        raise HTTPException(415, detail="Wybierz obraz JPG, PNG, TIFF albo BMP.")
    if target_dir and settings.mode != Mode.STATION:
        raise HTTPException(403, detail="Zapis w folderze jest tylko w trybie stanowiskowym.")
    limit = settings.max_upload_mb * 1024 * 1024
    image_bytes = await image.read(limit + 1)
    sidecar = await data.read(limit + 1)
    if len(image_bytes) > limit or len(sidecar) > limit:
        raise HTTPException(413, detail=f"Plik jest większy niż {settings.max_upload_mb} MB.")
    try:
        service.validate_key(key)
        restored, count = restore_image(image_bytes, suffix, sidecar, key)
    except (DeanonymizeError, ReversibleError) as exc:
        audit.record(sm, owner, "deanonymize_image", name, success=False)
        raise HTTPException(422, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 – uszkodzony obraz
        audit.record(sm, owner, "deanonymize_image", name, success=False)
        raise HTTPException(422, detail="Nie udało się odczytać obrazu.") from exc
    audit.record(sm, owner, "deanonymize_image", name, {"ENCRYPTED_AREA": count})

    out_name = restored_name(name)
    if not target_dir:
        return Response(
            restored,
            media_type=image.content_type or "application/octet-stream",
            headers={
                "Content-Disposition": f'attachment; filename="{out_name}"',
                "Cache-Control": "no-store",
                "X-Restored-Areas": str(count),
            },
        )
    folder = Path(target_dir)
    if not folder.is_dir():
        raise HTTPException(422, detail="Wybrany folder nie istnieje.")
    if files.same_or_inside(folder, request.app.state.workspace.root):
        raise HTTPException(422, detail="Nie można zapisać w katalogu roboczym aplikacji.")
    target = files.unique_path(folder, out_name)
    with target.open("xb") as f:  # „x”: nigdy nie nadpisuje
        f.write(restored)
    return RestoredImage(filename=target.name, saved_to=str(target), restored=count)

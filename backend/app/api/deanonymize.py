"""Deanonimizacja tekstu i plików (odszyfrowanie danych zaszyfrowanych kluczem AES)."""

import tempfile
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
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
from app.documents.pdf_redact import restore_pdf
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


class RestoredFile(BaseModel):
    filename: str
    saved_to: str
    restored: int


def restored_name(name: str) -> str:
    """„wniosek_zanonimizowany.png” → „wniosek_odszyfrowany.png”."""
    path = Path(Path(name).name)
    stem = path.stem.removesuffix("_zanonimizowany")
    return f"{stem}_odszyfrowany{path.suffix.lower()}"


SEALED_EXTENSIONS = (*ImageHandler.extensions, ".pdf")  # wymagają pliku `_szyfrogram.json`
FILE_EXTENSIONS = (*service.TEXT_EXTENSIONS, *SEALED_EXTENSIONS)


def _restore_text(workspace_root: Path, name: str, content: bytes, key: str) -> tuple[bytes, int]:
    """DOCX, XLSX, TXT, CSV: szyfrogramy w tekście pliku odszyfrowane na miejscu.

    Pliki pośrednie w katalogu roboczym aplikacji (ACL), usuwane od razu.
    """
    tmp = Path(tempfile.mkdtemp(prefix="odszyfrowanie-", dir=workspace_root))
    try:
        source = tmp / f"plik{Path(name).suffix.lower()}"
        target = tmp / f"wynik{Path(name).suffix.lower()}"
        source.write_bytes(content)
        try:
            counts = service.deanonymize_document(source, target, key)
        except DeanonymizeError:
            raise
        except Exception as exc:  # noqa: BLE001 – uszkodzony plik
            raise DeanonymizeError("Nie udało się odczytać pliku.") from exc
        if not counts.restored:
            raise DeanonymizeError(
                "W pliku nie znaleziono wartości zaszyfrowanych przez aplikację."
                if not counts.candidates
                else "Nieprawidłowy klucz: żadnej wartości w pliku nie udało się odszyfrować."
            )
        return target.read_bytes(), counts.restored
    finally:
        files.remove_tree(tmp)


@router.post(
    "/deanonymize/file",
    response_model=None,
    dependencies=[Depends(require_deanonymize)],
)
async def deanonymize_file(
    request: Request,
    file: UploadFile,
    key: Annotated[str, Form(min_length=1, max_length=64)],
    data: UploadFile | None = None,
    target_dir: Annotated[str | None, Form()] = None,
) -> Response | RestoredFile:
    """Deanonimizacja pliku wyeksportowanego z operatorem „Szyfrowanie (odwracalne)”.

    - DOCX, XLSX, TXT, CSV: szyfrogramy w tekście są odszyfrowane na miejscu.
    - PDF i obrazy: zaszyfrowane obszary wracają z pliku `_szyfrogram.json` (`data`),
      obszary zakryte innym operatorem zostają zakryte.

    Tryb stanowiskowy z `target_dir`: zapis nowego pliku w wybranym folderze (bez
    nadpisywania). Inaczej: plik w odpowiedzi do pobrania. Wynik nie jest zapisywany
    w aplikacji (zawiera dane osobowe).
    """
    settings: Settings = request.app.state.settings
    owner = get_owner(request)
    sm = request.app.state.db.sessionmaker
    name = Path(file.filename or "plik").name
    suffix = Path(name).suffix.lower()
    if suffix not in FILE_EXTENSIONS:
        raise HTTPException(
            415,
            detail="Wybierz plik DOCX, XLSX, TXT, CSV, PDF albo obraz (JPG, PNG, TIFF, BMP).",
        )
    sealed = suffix in SEALED_EXTENSIONS
    if sealed and data is None:
        raise HTTPException(
            422, detail="Dla PDF i obrazów wybierz też plik szyfrogramu (…_szyfrogram.json)."
        )
    if target_dir and settings.mode != Mode.STATION:
        raise HTTPException(403, detail="Zapis w folderze jest tylko w trybie stanowiskowym.")
    limit = settings.max_upload_mb * 1024 * 1024
    content = await file.read(limit + 1)
    sidecar = await data.read(limit + 1) if sealed and data is not None else b""
    if len(content) > limit or len(sidecar) > limit:
        raise HTTPException(413, detail=f"Plik jest większy niż {settings.max_upload_mb} MB.")
    try:
        service.validate_key(key)
        if suffix == ".pdf":
            restored, count = restore_pdf(content, sidecar, key)
        elif sealed:
            restored, count = restore_image(content, suffix, sidecar, key)
        else:
            restored, count = await run_in_threadpool(
                _restore_text, request.app.state.workspace.root, name, content, key
            )
    except (DeanonymizeError, ReversibleError) as exc:
        audit.record(sm, owner, "deanonymize_file", name, success=False)
        raise HTTPException(422, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 – uszkodzony plik
        audit.record(sm, owner, "deanonymize_file", name, success=False)
        raise HTTPException(422, detail="Nie udało się odczytać pliku.") from exc
    counts = {"ENCRYPTED_AREA" if sealed else "ENCRYPTED": count}
    audit.record(sm, owner, "deanonymize_file", name, counts)

    out_name = restored_name(name)
    if not target_dir:
        return Response(
            restored,
            media_type=file.content_type or "application/octet-stream",
            headers={
                "Content-Disposition": f'attachment; filename="{out_name}"',
                "Cache-Control": "no-store",
                "X-Restored-Count": str(count),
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
    return RestoredFile(filename=target.name, saved_to=str(target), restored=count)

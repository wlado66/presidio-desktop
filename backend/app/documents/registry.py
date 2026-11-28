"""Wybór obsługi dokumentu po rozszerzeniu."""

from pathlib import Path

from app.documents.base import DocumentHandler, UnsupportedFormatError
from app.documents.docx_files import DocxHandler
from app.documents.text_files import CsvHandler, TxtHandler
from app.documents.xlsx_files import XlsxHandler

HANDLERS: list[DocumentHandler] = [DocxHandler(), XlsxHandler(), TxtHandler(), CsvHandler()]
SUPPORTED_EXTENSIONS = tuple(ext for h in HANDLERS for ext in h.extensions)


def handler_for(path: Path | str) -> DocumentHandler:
    ext = Path(path).suffix.lower()
    for handler in HANDLERS:
        if ext in handler.extensions:
            return handler
    raise UnsupportedFormatError(
        f"Nieobsługiwany format pliku „{ext or 'bez rozszerzenia'}”. "
        f"Obsługiwane: {', '.join(SUPPORTED_EXTENSIONS)}."
    )

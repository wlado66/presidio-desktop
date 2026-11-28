"""Wybór obsługi dokumentu po rozszerzeniu."""

from pathlib import Path

from app.documents.base import DocumentHandler, UnsupportedFormatError
from app.documents.docx_files import DocxHandler
from app.documents.image_files import ImageHandler
from app.documents.pdf_redact import PdfHandler
from app.documents.text_files import CsvHandler, TxtHandler
from app.documents.xlsx_files import XlsxHandler
from app.documents.xml_files import XmlHandler
from app.documents.zip_files import ZipHandler

FILE_HANDLERS: list[DocumentHandler] = [
    DocxHandler(),
    XlsxHandler(),
    TxtHandler(),
    CsvHandler(),
    XmlHandler(),
    PdfHandler(),
    ImageHandler(),
]


def _file_handler(name: str) -> DocumentHandler | None:
    ext = Path(name).suffix.lower()
    return next((h for h in FILE_HANDLERS if ext in h.extensions), None)


HANDLERS: list[DocumentHandler] = [*FILE_HANDLERS, ZipHandler(_file_handler)]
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

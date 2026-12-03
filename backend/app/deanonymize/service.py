"""Deanonimizacja: odszyfrowanie wartości zaszyfrowanych operatorem „szyfrowanie” (AES).

Presidio ``DeanonymizeEngine`` potrzebuje pozycji zaszyfrowanych fragmentów. W tekście
wklejonym przez użytkownika ich nie znamy, więc szukamy tokenów w alfabecie base64url
o długości szyfrogramu Presidio (IV + bloki AES) i odszyfrowujemy te, które pasują do klucza.
"""

from __future__ import annotations

import base64
import binascii
import re
from pathlib import Path

from presidio_anonymizer import DeanonymizeEngine
from presidio_anonymizer.entities import InvalidParamError, OperatorConfig, OperatorResult
from presidio_anonymizer.operators import Decrypt, Encrypt
from pydantic import BaseModel

from app.documents.base import DocumentHandler
from app.documents.docx_files import DocxHandler
from app.documents.text_files import CsvHandler, TxtHandler
from app.documents.xlsx_files import XlsxHandler

TOKEN = re.compile(r"(?<![A-Za-z0-9_\-=])[A-Za-z0-9_\-]{43,}={0,2}(?![A-Za-z0-9_\-=])")
ENTITY = "ENCRYPTED"


class DeanonymizeError(ValueError):
    pass


class DecryptedItem(BaseModel):
    start: int  # pozycja w tekście wynikowym
    end: int
    text: str


class DeanonymizeResult(BaseModel):
    text: str
    items: list[DecryptedItem]
    candidates: int  # tokeny wyglądające na szyfrogram
    failed: int  # tokeny, których nie dało się odszyfrować tym kluczem


def validate_key(key: str) -> None:
    try:
        Encrypt().validate({"key": key})
    except InvalidParamError as exc:
        raise DeanonymizeError(
            "Klucz musi mieć 16, 24 albo 32 znaki (AES-128, 192 albo 256 bitów)."
        ) from exc


def _looks_encrypted(token: str) -> bool:
    if len(token) % 4:
        return False
    try:
        raw = base64.urlsafe_b64decode(token)
    except (binascii.Error, ValueError):
        return False
    return len(raw) >= 32 and len(raw) % 16 == 0  # IV (16 B) + co najmniej jeden blok


def _decrypts(token: str, key: str) -> bool:
    try:
        value = Decrypt().operate(token, {"key": key})
    except (ValueError, UnicodeDecodeError):
        return False
    return value.isprintable() or all(c.isprintable() or c in "\r\n\t" for c in value)


def deanonymize(text: str, key: str) -> DeanonymizeResult:
    validate_key(key)
    candidates = [m for m in TOKEN.finditer(text) if _looks_encrypted(m.group())]
    found = [m for m in candidates if _decrypts(m.group(), key)]
    if not found:
        return DeanonymizeResult(
            text=text, items=[], candidates=len(candidates), failed=len(candidates)
        )
    result = DeanonymizeEngine().deanonymize(  # type: ignore[no-untyped-call]
        text=text,
        entities=[OperatorResult(start=m.start(), end=m.end(), entity_type=ENTITY) for m in found],
        operators={"DEFAULT": OperatorConfig("decrypt", {"key": key})},
    )
    items = sorted(
        (DecryptedItem(start=i.start, end=i.end, text=i.text) for i in result.items),
        key=lambda i: i.start,
    )
    return DeanonymizeResult(
        text=result.text,
        items=items,
        candidates=len(candidates),
        failed=len(candidates) - len(found),
    )


# Formaty, w których szyfrogram jest tekstem w pliku: odszyfrowanie na miejscu.
TEXT_HANDLERS: list[DocumentHandler] = [DocxHandler(), XlsxHandler(), TxtHandler(), CsvHandler()]
TEXT_EXTENSIONS = tuple(ext for h in TEXT_HANDLERS for ext in h.extensions)


class DocumentCounts(BaseModel):
    restored: int  # odszyfrowane wartości
    candidates: int  # wartości wyglądające na szyfrogram
    failed: int


def deanonymize_document(source: Path, target: Path, key: str) -> DocumentCounts:
    """Zapisuje do `target` kopię `source` (DOCX, XLSX, TXT, CSV) z odszyfrowanymi
    wartościami. DOCX zachowuje formatowanie (zmiana w fragmentach akapitu).

    Gdy nie ma czego odszyfrować, `target` nie powstaje.
    """
    validate_key(key)
    ext = source.suffix.lower()
    handler = next((h for h in TEXT_HANDLERS if ext in h.extensions), None)
    if handler is None:
        raise DeanonymizeError(f"Format „{ext}” nie jest obsługiwany.")
    replacements: dict[str, str] = {}
    restored = candidates = failed = 0
    for segment in handler.extract(source):
        result = deanonymize(segment.text, key)
        candidates += result.candidates
        failed += result.failed
        if result.items:
            restored += len(result.items)
            replacements[segment.id] = result.text
    if replacements:
        handler.write(source, target, replacements)
    return DocumentCounts(restored=restored, candidates=candidates, failed=failed)

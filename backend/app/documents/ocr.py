"""Lokalny OCR (Tesseract przez pytesseract): słowa z ramkami i PDF z warstwą tekstu.

Tekst z OCR jest budowany deterministycznie (słowa w linii oddzielone spacją, linie znakiem
nowej linii), żeby pozycje znaków z analizy dało się zamienić z powrotem na ramki.
Wyniki są pamiętane w procesie (klucz: skrót obrazu), więc eksport nie powtarza OCR.
"""

from __future__ import annotations

import hashlib
import shutil
import threading
from collections import OrderedDict
from dataclasses import dataclass

import pytesseract
from PIL import Image

_config: dict[str, str | int | None] = {"cmd": None, "languages": "pol+eng", "dpi": 300}
_cache: OrderedDict[str, list[OcrWord]] = OrderedDict()
_lock = threading.Lock()
CACHE_SIZE = 64


class OcrUnavailableError(RuntimeError):
    """Tesseract nie jest zainstalowany albo brakuje danych językowych."""


@dataclass(frozen=True)
class OcrWord:
    text: str
    x0: int
    y0: int
    x1: int
    y1: int
    line: tuple[int, int, int, int]  # (strona, blok, akapit, linia) z Tesseracta


def configure(cmd: str | None, languages: str, dpi: int = 300) -> None:
    _config["cmd"] = cmd
    _config["languages"] = languages
    _config["dpi"] = dpi
    if cmd:
        pytesseract.pytesseract.tesseract_cmd = cmd


def dpi() -> int:
    return int(_config["dpi"] or 300)


def available() -> bool:
    cmd = str(_config["cmd"] or "tesseract")
    if not shutil.which(cmd):
        return False
    try:
        langs = set(pytesseract.get_languages(config=""))
    except Exception:  # noqa: BLE001
        return False
    return all(lang in langs for lang in str(_config["languages"]).split("+"))


def _languages() -> str:
    return str(_config["languages"])


def _key(image: Image.Image) -> str:
    h = hashlib.sha256(image.tobytes())
    h.update(f"{image.mode}{image.size}{_languages()}".encode())
    return h.hexdigest()


def ocr_words(image: Image.Image) -> list[OcrWord]:
    key = _key(image)
    with _lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]
    try:
        data = pytesseract.image_to_data(
            image, lang=_languages(), output_type=pytesseract.Output.DICT
        )
    except pytesseract.TesseractNotFoundError as exc:
        raise OcrUnavailableError(
            "Brak programu Tesseract OCR. Zainstaluj go albo podaj ścieżkę w ustawieniach."
        ) from exc
    except pytesseract.TesseractError as exc:
        raise OcrUnavailableError(f"Błąd OCR: {exc.message}") from exc
    words: list[OcrWord] = []
    for i, text in enumerate(data["text"]):
        if not str(text).strip():
            continue
        left, top, w, h = data["left"][i], data["top"][i], data["width"][i], data["height"][i]
        line = (data["page_num"][i], data["block_num"][i], data["par_num"][i], data["line_num"][i])
        words.append(OcrWord(str(text), left, top, left + w, top + h, line))
    with _lock:
        _cache[key] = words
        while len(_cache) > CACHE_SIZE:
            _cache.popitem(last=False)
    return words


def build_text(words: list[OcrWord]) -> tuple[str, list[tuple[int, int, OcrWord]]]:
    """Tekst z OCR i pozycje słów w nim: [(początek, koniec, słowo)]."""
    parts: list[str] = []
    spans: list[tuple[int, int, OcrWord]] = []
    pos = 0
    prev_line: tuple[int, int, int, int] | None = None
    for word in words:
        if prev_line is not None:
            sep = " " if word.line == prev_line else "\n"
            parts.append(sep)
            pos += 1
        spans.append((pos, pos + len(word.text), word))
        parts.append(word.text)
        pos += len(word.text)
        prev_line = word.line
    return "".join(parts), spans


def boxes_for_range(
    spans: list[tuple[int, int, OcrWord]], start: int, end: int
) -> list[tuple[int, int, int, int]]:
    """Ramki (w pikselach obrazu) słów objętych zakresem [start, end), część słowa
    proporcjonalnie do liczby znaków; kolejne słowa w linii są łączone w jedną ramkę."""
    boxes: list[tuple[int, int, int, int]] = []
    last_line: tuple[int, int, int, int] | None = None
    for w_start, w_end, word in spans:
        if w_end <= start or w_start >= end:
            continue
        n = max(w_end - w_start, 1)
        width = word.x1 - word.x0
        a = max(start - w_start, 0) / n
        b = min(end - w_start, n) / n
        box = (word.x0 + int(width * a), word.y0, word.x0 + int(round(width * b)), word.y1)
        if boxes and last_line == word.line:
            x0, y0, x1, y1 = boxes[-1]
            boxes[-1] = (min(x0, box[0]), min(y0, box[1]), max(x1, box[2]), max(y1, box[3]))
        else:
            boxes.append(box)
        last_line = word.line
    return boxes


def image_to_pdf(image: Image.Image, dpi: int) -> bytes:
    """Jednostronicowy PDF: obraz + niewidoczna warstwa tekstu z OCR (przeszukiwalny)."""
    try:
        data = pytesseract.image_to_pdf_or_hocr(
            image, extension="pdf", lang=_languages(), config=f"--dpi {dpi}"
        )
    except pytesseract.TesseractNotFoundError as exc:
        raise OcrUnavailableError("Brak programu Tesseract OCR.") from exc
    return bytes(data)

"""Obrazy PNG/JPG/TIFF/BMP: OCR, zamalowanie wykrytych miejsc, zapis bez metadanych (EXIF)."""

from __future__ import annotations

import io
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageSequence

from app.documents import image_reversible, ocr
from app.documents.base import (
    Box,
    DocumentHandler,
    PageView,
    Segment,
    Span,
    UnsupportedFormatError,
)
from app.documents.image_reversible import PixelBox
from app.documents.pdf_redact import _changed_ranges, _ocr_words, _png

FILL = (0, 0, 0)


def _frames(path: Path | io.BytesIO) -> list[Image.Image]:
    try:
        with Image.open(path) as img:
            return [frame.convert("RGB") for frame in ImageSequence.Iterator(img)]
    except OSError as exc:
        raise UnsupportedFormatError("Nie udało się odczytać obrazu.") from exc


def _pixel_boxes(frame: Image.Image, ranges: list[Span], regions: list[Box]) -> list[PixelBox]:
    """Prostokąty do zamalowania w pikselach (koniec bez włączenia): słowa z OCR objęte
    zakresami (z marginesem 2 px) i ręczne prostokąty (ułamki obrazu)."""
    boxes: list[PixelBox] = []
    if ranges:
        _, words = ocr.build_text(ocr.ocr_words(frame))
        for start, end, _ in ranges:
            for x0, y0, x1, y1 in ocr.boxes_for_range(words, start, end):
                boxes.append((x0 - 2, y0 - 2, x1 + 3, y1 + 3))
    w, h = frame.size
    for fx0, fy0, fx1, fy1 in regions:
        boxes.append(
            (
                math.floor(fx0 * w),
                math.floor(fy0 * h),
                math.ceil(fx1 * w) + 1,
                math.ceil(fy1 * h) + 1,
            )
        )
    return boxes


def _paint(frame: Image.Image, boxes: list[PixelBox]) -> Image.Image:
    """Zamalowuje prostokąty i zwraca nowy obraz z samych pikseli: bez EXIF, XMP,
    komentarzy i miniatur."""
    draw = ImageDraw.Draw(frame)
    for x0, y0, x1, y1 in boxes:
        draw.rectangle((x0, y0, x1 - 1, y1 - 1), fill=FILL)
    return Image.frombytes("RGB", frame.size, frame.tobytes())


def _redact(frame: Image.Image, ranges: list[Span], regions: list[Box]) -> Image.Image:
    """Klatka z zamalowanymi zakresami tekstu (OCR) i ręcznymi prostokątami.

    Ta sama funkcja tworzy eksport i podgląd wyniku, więc podgląd pokazuje dokładnie to,
    co trafi do pliku.
    """
    return _paint(frame, _pixel_boxes(frame, ranges, regions))


def _save(frames: list[Image.Image], target: Path | io.BytesIO, suffix: str) -> None:
    fmt = {".jpg": "JPEG", ".jpeg": "JPEG", ".tif": "TIFF", ".tiff": "TIFF"}.get(
        suffix.lower(), suffix.lower().lstrip(".").upper()
    )
    options = {"quality": 92} if fmt == "JPEG" else {}
    if len(frames) > 1:
        frames[0].save(target, format=fmt, save_all=True, append_images=frames[1:])
    else:
        frames[0].save(target, format=fmt, **options)


def restore_image(data: bytes, suffix: str, sidecar: bytes, key: str) -> tuple[bytes, int]:
    """Obraz eksportu z przywróconymi obszarami zaszyfrowanymi przy eksporcie.

    Zwraca zawartość pliku (ten sam format) i liczbę przywróconych obszarów.
    Nic nie zapisuje na dysku.
    """
    frames = _frames(io.BytesIO(data))
    count = image_reversible.restore(frames, sidecar, key, data)
    out = io.BytesIO()
    _save([Image.frombytes("RGB", f.size, f.tobytes()) for f in frames], out, suffix)
    return out.getvalue(), count


class ImageHandler(DocumentHandler):
    extensions = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp")

    def extract(self, source: Path) -> list[Segment]:
        frames = _frames(source)
        segments = []
        for n, frame in enumerate(frames):
            text, _ = ocr.build_text(ocr.ocr_words(frame))
            if text.strip():
                where = "Obraz (OCR)" if len(frames) == 1 else f"Strona {n + 1} (OCR)"
                segments.append(Segment(f"f{n}", where, text))
        return segments

    def warnings(self, source: Path) -> list[str]:
        return ["Tekst odczytano przez OCR. Sprawdź obraz także wzrokowo (np. podpisy, twarze)."]

    def pages(self, source: Path) -> list[PageView]:
        frames = _frames(source)
        views = []
        for n, frame in enumerate(frames):
            text, spans = ocr.build_text(ocr.ocr_words(frame))
            label = "Obraz" if len(frames) == 1 else f"Strona {n + 1}"
            views.append(
                PageView(
                    index=n,
                    label=label,
                    width=float(frame.width),
                    height=float(frame.height),
                    segment_id=f"f{n}" if text.strip() else None,
                    words=_ocr_words(spans, frame.size),
                )
            )
        return views

    def render_page(self, source: Path, index: int, max_px: int) -> bytes:
        frames = _frames(source)
        if not 0 <= index < len(frames):
            raise UnsupportedFormatError("Nie ma takiej strony.")
        return _png(frames[index], max_px)

    def write(self, source: Path, target: Path, replacements: dict[str, str]) -> None:
        spans: dict[str, list[Span]] = {}
        for n, frame in enumerate(_frames(source)):
            new = replacements.get(f"f{n}")
            if new is not None:
                text, _ = ocr.build_text(ocr.ocr_words(frame))
                spans[f"f{n}"] = _changed_ranges(text, new)
        self.write_spans(source, target, replacements, spans)

    def write_spans(
        self,
        source: Path,
        target: Path,
        replacements: dict[str, str],
        spans: dict[str, list[Span]],
        regions: dict[int, list[Box]] | None = None,
        *,
        blackout: bool = False,
    ) -> dict[str, str]:
        # Obraz zawsze jest zamalowany na czarno (także w trybie etykiet), bez warstwy tekstu.
        frames = _frames(source)
        out = [
            _redact(frame, spans.get(f"f{n}", []), (regions or {}).get(n, []))
            for n, frame in enumerate(frames)
        ]
        _save(out, target, source.suffix)
        return {}  # obraz nie ma warstwy tekstu

    def seal_reversible(
        self,
        source: Path,
        exported: Path,
        reversible: dict[str, list[Span]],
        reversible_regions: dict[int, list[Box]],
        covered: dict[str, list[Span]],
        covered_regions: dict[int, list[Box]],
        key: str,
    ) -> bytes:
        """Plik szyfrogramu: oryginalne piksele obszarów `reversible` zaszyfrowane kluczem.

        `covered` to obszary zakryte nieodwracalnie (zostają zamalowane po przywróceniu).
        """
        frames = _frames(source)
        areas = {
            n: image_reversible.FrameAreas(
                reversible=_pixel_boxes(
                    frame, reversible.get(f"f{n}", []), reversible_regions.get(n, [])
                ),
                covered=_pixel_boxes(frame, covered.get(f"f{n}", []), covered_regions.get(n, [])),
            )
            for n, frame in enumerate(frames)
        }
        return image_reversible.seal(frames, areas, key, exported.read_bytes())

    def render_redacted(
        self, source: Path, index: int, spans: list[Span], regions: list[Box], max_px: int
    ) -> bytes:
        frames = _frames(source)
        if not 0 <= index < len(frames):
            raise UnsupportedFormatError("Nie ma takiej strony.")
        return _png(_redact(frames[index], spans, regions), max_px)

    def all_text(self, path: Path) -> str:
        return "\n".join(ocr.build_text(ocr.ocr_words(f))[0] for f in _frames(path))

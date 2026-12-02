"""Obrazy PNG/JPG/TIFF/BMP: OCR, zamalowanie wykrytych miejsc, zapis bez metadanych (EXIF)."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageSequence

from app.documents import ocr
from app.documents.base import (
    Box,
    DocumentHandler,
    PageView,
    Segment,
    Span,
    UnsupportedFormatError,
)
from app.documents.pdf_redact import _changed_ranges, _draw_boxes, _ocr_words, _png

FILL = (0, 0, 0)


def _frames(path: Path) -> list[Image.Image]:
    try:
        with Image.open(path) as img:
            return [frame.convert("RGB") for frame in ImageSequence.Iterator(img)]
    except OSError as exc:
        raise UnsupportedFormatError("Nie udało się odczytać obrazu.") from exc


def _redact(frame: Image.Image, ranges: list[Span], regions: list[Box]) -> Image.Image:
    """Klatka z zamalowanymi zakresami tekstu (OCR) i ręcznymi prostokątami.

    Zwraca nowy obraz z samych pikseli: bez EXIF, XMP, komentarzy i miniatur. Ta sama
    funkcja tworzy eksport i podgląd wyniku, więc podgląd pokazuje dokładnie to, co
    trafi do pliku.
    """
    if ranges:
        _, words = ocr.build_text(ocr.ocr_words(frame))
        draw = ImageDraw.Draw(frame)
        for start, end, _ in ranges:
            for x0, y0, x1, y1 in ocr.boxes_for_range(words, start, end):
                draw.rectangle((x0 - 2, y0 - 2, x1 + 2, y1 + 2), fill=FILL)
    _draw_boxes(ImageDraw.Draw(frame), regions, frame.size)
    return Image.frombytes("RGB", frame.size, frame.tobytes())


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
    ) -> dict[str, str]:
        frames = _frames(source)
        out = [
            _redact(frame, spans.get(f"f{n}", []), (regions or {}).get(n, []))
            for n, frame in enumerate(frames)
        ]
        fmt = {".jpg": "JPEG", ".jpeg": "JPEG", ".tif": "TIFF", ".tiff": "TIFF"}.get(
            source.suffix.lower(), source.suffix.lower().lstrip(".").upper()
        )
        options = {"quality": 92} if fmt == "JPEG" else {}
        if len(out) > 1:
            out[0].save(target, format=fmt, save_all=True, append_images=out[1:])
        else:
            out[0].save(target, format=fmt, **options)
        return {}  # obraz nie ma warstwy tekstu

    def render_redacted(
        self, source: Path, index: int, spans: list[Span], regions: list[Box], max_px: int
    ) -> bytes:
        frames = _frames(source)
        if not 0 <= index < len(frames):
            raise UnsupportedFormatError("Nie ma takiej strony.")
        return _png(_redact(frames[index], spans, regions), max_px)

    def all_text(self, path: Path) -> str:
        return "\n".join(ocr.build_text(ocr.ocr_words(f))[0] for f in _frames(path))

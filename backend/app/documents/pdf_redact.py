"""PDF: prawdziwa redakcja stron tekstowych i zamalowanie + OCR dla skanów.

Cały kod PyMuPDF (AGPL-3.0, jak cały projekt) jest w tym
module, za interfejsem DocumentHandler, żeby dało się go wymienić.

- Strona z warstwą tekstu: segment = tekst strony zbudowany ze znaków (z ramkami).
  Eksport: add_redact_annot + apply_redactions usuwa tekst (i piksele obrazów) pod polami,
  reszta strony zostaje zaznaczalna i przeszukiwalna.
- Strona bez tekstu (skan): segment = tekst z OCR. Eksport: obraz strony z zamalowanymi
  miejscami PII, potem OCR Tesseract tworzy stronę z warstwą tekstu już bez danych.
  Strona skanu bez redakcji też dostaje warstwę OCR (cały wynik ma być przeszukiwalny).
- Zawsze: usunięte metadane, XMP, załączniki, adnotacje, formularze, JavaScript, linki;
  zapis bez trybu przyrostowego (bez historii zmian).
- Operator „Szyfrowanie (odwracalne)”: szyfrogram (44+ znaki) nie mieści się w polu
  redakcji, więc strony z takimi wykryciami trafiają do pliku `_szyfrogram.json`
  w wersji zakrytej tylko w miejscach innych operatorów (zaszyfrowane kluczem AES-GCM).
  Przywrócenie podmienia te strony w eksporcie.
"""

from __future__ import annotations

import base64
import binascii
import difflib
import io
import json
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pdfplumber
import pymupdf
from PIL import Image, ImageDraw

from app.documents import image_reversible, ocr
from app.documents.base import (
    Box,
    DocumentHandler,
    PageView,
    PageWord,
    Segment,
    Span,
    UnsupportedFormatError,
)

MIN_TEXT_CHARS = 20  # mniej znaków na stronie z obrazem = skan
FILL = (0, 0, 0)
NOTE_MARGIN = 50
SEALED_FORMAT = "anonimizator/pdf-szyfrogram"


@dataclass
class _Page:
    kind: str  # "text", "scan" albo "empty"
    text: str
    chars: list[Any]  # tekst: ramka (pymupdf.Rect) każdego znaku albo None (separator)
    spans: list[tuple[int, int, ocr.OcrWord]]  # skan: słowa OCR
    scale: float  # skan: punkty PDF na piksel obrazu


def _text_page(page: Any) -> tuple[str, list[Any]]:
    parts: list[str] = []
    rects: list[Any] = []
    raw = page.get_text("rawdict", flags=pymupdf.TEXT_PRESERVE_WHITESPACE)
    for block in raw.get("blocks", []):
        if block.get("type") != 0:
            continue
        if parts:
            parts.append("\n")
            rects.append(None)
        for li, line in enumerate(block.get("lines", [])):
            if li:
                parts.append("\n")
                rects.append(None)
            for span in line.get("spans", []):
                for ch in span.get("chars", []):
                    parts.append(ch["c"])
                    rects.append(pymupdf.Rect(ch["bbox"]))
    return "".join(parts), rects


def _kind(page: Any, text: str) -> str:
    """„text” (ma warstwę tekstu), „scan” (obraz bez tekstu) albo „empty”."""
    if len(text.strip()) >= MIN_TEXT_CHARS or (text.strip() and not page.get_images()):
        return "text"
    return "scan" if page.get_images() else "empty"


def _render(page: Any, dpi: int) -> Image.Image:
    pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB, alpha=False)
    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


def _changed_ranges(old: str, new: str) -> list[tuple[int, int, str]]:
    """Zakresy starego tekstu do zakrycia i tekst zastępczy (jak w DOCX: łączymy bliskie)."""
    spans: list[list[Any]] = []
    matcher = difflib.SequenceMatcher(a=old, b=new, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        if spans and i1 - spans[-1][1] <= 2:
            spans[-1][1], spans[-1][3] = i2, j2
        else:
            spans.append([i1, i2, j1, j2])
    return [(i1, i2, new[j1:j2]) for i1, i2, j1, j2 in spans if i2 > i1]


def _line_rects(chars: list[Any], start: int, end: int) -> list[Any]:
    """Ramki redakcji, po jednej na linię. Lekko zwężone, żeby nie zahaczyć o sąsiednie
    znaki (MuPDF usuwa każdy znak, który zachodzi na pole redakcji)."""
    out: list[Any] = []
    for rect in chars[start:end]:
        if rect is None or rect.is_empty:
            continue
        if out and abs(out[-1].y0 - rect.y0) < 2 and rect.x0 >= out[-1].x0 - 1:
            out[-1] |= rect
        else:
            out.append(pymupdf.Rect(rect))
    shrunk = []
    for r in out:
        dx = min(0.6, r.width * 0.05)
        dy = r.height * 0.15
        shrunk.append(pymupdf.Rect(r.x0 + dx, r.y0 + dy, r.x1 - dx, r.y1 - dy))
    return shrunk


def _text_words(text: str, chars: list[Any], width: float, height: float) -> list[PageWord]:
    """Słowa strony tekstowej (ciągi znaków bez odstępów) z ramkami jako ułamki strony."""
    words: list[PageWord] = []
    start: int | None = None
    for i in range(len(text) + 1):
        boundary = i == len(text) or text[i].isspace() or chars[i] is None
        if boundary:
            if start is not None:
                rects = [chars[j] for j in range(start, i) if chars[j] is not None]
                if rects:
                    box = pymupdf.Rect(rects[0])
                    for r in rects[1:]:
                        box |= r
                    words.append(PageWord(start, i, _fraction(box, width, height)))
            start = None
        elif start is None:
            start = i
    return words


def _fraction(rect: Any, width: float, height: float) -> Box:
    return (
        max(rect.x0 / width, 0.0),
        max(rect.y0 / height, 0.0),
        min(rect.x1 / width, 1.0),
        min(rect.y1 / height, 1.0),
    )


def _ocr_words(spans: list[tuple[int, int, ocr.OcrWord]], size: tuple[int, int]) -> list[PageWord]:
    w, h = size
    return [
        PageWord(a, b, (word.x0 / w, word.y0 / h, min(word.x1 / w, 1.0), min(word.y1 / h, 1.0)))
        for a, b, word in spans
    ]


def _png(image: Image.Image, max_px: int) -> bytes:
    image = image.copy()
    image.thumbnail((max_px, max_px))
    buf = io.BytesIO()
    image.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


class PdfHandler(DocumentHandler):
    extensions = (".pdf",)

    @property
    def dpi(self) -> int:
        return ocr.dpi()

    def _open(self, source: Path) -> Any:
        try:
            doc = pymupdf.open(str(source))
        except Exception as exc:  # noqa: BLE001
            raise UnsupportedFormatError("Plik nie jest poprawnym PDF.") from exc
        if doc.needs_pass:
            raise UnsupportedFormatError(
                "PDF jest zabezpieczony hasłem. Usuń hasło i wczytaj plik ponownie."
            )
        return doc

    def _page(self, page: Any) -> _Page:
        text, chars = _text_page(page)
        kind = _kind(page, text)
        if kind == "text":
            return _Page("text", text, chars, [], 1.0)
        if kind == "empty":
            return _Page("empty", "", [], [], 1.0)
        image = _render(page, self.dpi)
        words = ocr.ocr_words(image)
        ocr_text, spans = ocr.build_text(words)
        return _Page("scan", ocr_text, [], spans, page.rect.width / image.width)

    def extract(self, source: Path) -> list[Segment]:
        segments: list[Segment] = []
        with self._open(source) as doc:
            for n, page in enumerate(doc):
                info = self._page(page)
                if info.kind == "empty" or not info.text.strip():
                    continue
                where = f"Strona {n + 1}" + (" (skan, OCR)" if info.kind == "scan" else "")
                segments.append(Segment(f"p{n}", where, info.text))
        return segments

    def warnings(self, source: Path) -> list[str]:
        out: list[str] = []
        with self._open(source) as doc:
            scans = [n + 1 for n, page in enumerate(doc) if self._page_kind(page) == "scan"]
            if scans:
                out.append(
                    "Strony bez warstwy tekstu (skany) odczytano przez OCR: "
                    + ", ".join(map(str, scans))
                    + ". Sprawdź wykrycia szczególnie uważnie."
                )
            if doc.embfile_count() or any(page.first_annot for page in doc):
                out.append("Załączniki i adnotacje PDF zostaną usunięte z eksportu.")
        return out

    def pages(self, source: Path) -> list[PageView]:
        views: list[PageView] = []
        with self._open(source) as doc:
            for n, page in enumerate(doc):
                info = self._page(page)
                width, height = page.rect.width, page.rect.height
                if info.kind == "text":
                    words = _text_words(info.text, info.chars, width, height)
                elif info.kind == "scan":
                    size = (round(width / info.scale), round(height / info.scale))
                    words = _ocr_words(info.spans, size)
                else:
                    words = []
                has_text = info.kind != "empty" and bool(info.text.strip())
                views.append(
                    PageView(
                        index=n,
                        label=f"Strona {n + 1}" + (" (skan, OCR)" if info.kind == "scan" else ""),
                        width=width,
                        height=height,
                        segment_id=f"p{n}" if has_text else None,
                        words=words,
                    )
                )
        return views

    def render_page(self, source: Path, index: int, max_px: int) -> bytes:
        with self._open(source) as doc:
            if not 0 <= index < doc.page_count:
                raise UnsupportedFormatError("Nie ma takiej strony.")
            page = doc[index]
            dpi = max(36, min(200, int(72 * max_px / max(page.rect.width, page.rect.height))))
            return _png(_render(page, dpi), max_px)

    @staticmethod
    def _page_kind(page: Any) -> str:
        return _kind(page, _text_page(page)[0])

    def write(self, source: Path, target: Path, replacements: dict[str, str]) -> None:
        """Bez dokładnych zakresów: zakresy z porównania starego i nowego tekstu."""
        spans: dict[str, list[Span]] = {}
        with self._open(source) as doc:
            for n, page in enumerate(doc):
                new = replacements.get(f"p{n}")
                if new is not None:
                    spans[f"p{n}"] = _changed_ranges(self._page(page).text, new)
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
        """Każda strona skanu dostaje warstwę tekstu z OCR, także strona bez redakcji.

        `regions`: ręcznie zaznaczone prostokąty (ułamki strony). Na stronie tekstowej to
        prawdziwa redakcja (usuwa tekst i piksele pod prostokątem), na skanie zamalowanie
        obrazu przed OCR.

        Zwraca tekst warstwy OCR stron skanu bez redakcji (id segmentu → tekst), żeby
        eksport mógł sprawdzić, czy nie ma w nim danych pominiętych w przeglądzie.
        Strony z warstwą tekstu (także w PDF mieszanym) nie przechodzą ponownie OCR.

        `blackout` (tryb „Czarne zacienienie”): pola redakcji są czarne bez etykiety typu;
        tekst pod nimi i tak jest trwale usuwany (apply_redactions).
        """
        unredacted: dict[str, str] = {}
        with self._open(source) as doc:
            scanned: dict[int, bytes] = {}
            for n, page in enumerate(doc):
                ranges = spans.get(f"p{n}", [])
                boxes = (regions or {}).get(n, [])
                if not ranges and not boxes:
                    if self._page_kind(page) == "scan":
                        scanned[n] = ocr.image_to_pdf(_render(page, self.dpi), self.dpi)
                        with pymupdf.open(stream=scanned[n], filetype="pdf") as layer:
                            unredacted[f"p{n}"] = layer[0].get_text()
                    continue
                info = self._page(page) if ranges else _Page(self._page_kind(page), "", [], [], 1.0)
                if info.kind != "scan":  # strona tekstowa lub pusta: redakcja prostokątów
                    for x0, y0, x1, y1 in boxes:
                        w, h = page.rect.width, page.rect.height
                        page.add_redact_annot(
                            pymupdf.Rect(x0 * w, y0 * h, x1 * w, y1 * h), fill=FILL
                        )
                if info.kind == "text":
                    for start, end, label in ranges:
                        for i, rect in enumerate(_line_rects(info.chars, start, end)):
                            page.add_redact_annot(
                                rect,
                                text=label if i == 0 and not blackout else None,
                                fontname="helv",
                                fontsize=min(8.0, max(rect.height * 0.7, 4.0)),
                                fill=FILL,
                                text_color=(1, 1, 1),
                            )
                elif info.kind == "scan":
                    image = _render(page, self.dpi)
                    draw = ImageDraw.Draw(image)
                    for start, end, _ in ranges:
                        for x0, y0, x1, y1 in ocr.boxes_for_range(info.spans, start, end):
                            draw.rectangle((x0 - 2, y0 - 2, x1 + 2, y1 + 2), fill=FILL)
                    _draw_boxes(draw, boxes, image.size)
                    scanned[n] = ocr.image_to_pdf(image, self.dpi)
            for page in doc:
                page.apply_redactions(
                    images=pymupdf.PDF_REDACT_IMAGE_PIXELS,
                    graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED,
                )
            doc.scrub(
                attached_files=True,
                clean_pages=True,
                embedded_files=True,
                hidden_text=True,
                javascript=True,
                metadata=True,
                redactions=True,
                remove_links=True,
                reset_fields=True,
                reset_responses=True,
                thumbnails=True,
                xml_metadata=True,
            )
            for page in doc:  # adnotacje i pola formularzy, które przetrwały scrub
                for annot in list(page.annots() or []):
                    page.delete_annot(annot)
                for widget in list(page.widgets() or []):
                    page.delete_widget(widget)
            # Skany: strona zastąpiona obrazem po zamalowaniu + warstwą tekstu z OCR.
            for n, pdf_bytes in scanned.items():
                rect = doc[n].rect
                with pymupdf.open(stream=pdf_bytes, filetype="pdf") as ocr_doc:
                    new_page = doc.new_page(pno=n, width=rect.width, height=rect.height)
                    new_page.show_pdf_page(new_page.rect, ocr_doc, 0)
                doc.delete_page(n + 1)
            doc.set_metadata({})
            doc.save(str(target), garbage=4, deflate=True, clean=True)
        return unredacted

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
        """Plik szyfrogramu: strony z obszarami `reversible`, zakryte tylko w miejscach
        `covered` (te zostają nieodwracalne), zaszyfrowane kluczem.

        Strony są redagowane tak jak eksport (ta sama funkcja), więc po przywróceniu
        wyglądają jak eksport bez zakrycia zaszyfrowanych wartości. Skany dostają warstwę
        OCR. Plik jest związany z gotowym eksportem `exported` (po dopisaniu przypisu).
        """
        pages = sorted(
            {int(k[1:]) for k, v in reversible.items() if v}
            | {n for n, v in reversible_regions.items() if v}
        )
        areas = sum(
            len(reversible.get(f"p{n}", [])) + len(reversible_regions.get(n, [])) for n in pages
        )
        tmp = exported.parent
        sub_src = tmp / f".{uuid.uuid4().hex}.pdf"
        sub_out = tmp / f".{uuid.uuid4().hex}.pdf"
        try:
            with self._open(source) as doc:
                doc.select(pages)
                doc.save(str(sub_src))
            self.write_spans(
                sub_src,
                sub_out,
                {},
                {f"p{i}": covered.get(f"p{n}", []) for i, n in enumerate(pages)},
                {i: covered_regions.get(n, []) for i, n in enumerate(pages)},
            )
            pdf = sub_out.read_bytes()
        finally:
            sub_src.unlink(missing_ok=True)
            sub_out.unlink(missing_ok=True)
        payload = {"pages": pages, "areas": areas, "pdf": base64.b64encode(pdf).decode("ascii")}
        return image_reversible.seal_payload(
            json.dumps(payload).encode("utf-8"),
            key,
            exported.read_bytes(),
            SEALED_FORMAT,
            "file_sha256",
        )

    def append_note(self, path: Path, lines: list[str]) -> bool:
        html = "".join(
            f'<p style="font-family: sans-serif; font-size: 8pt; font-style: italic; '
            f'margin: 0 0 4pt 0">{_escape(line)}</p>'
            for line in lines
        )
        with self._open(path) as doc:
            page = doc[-1]
            bottom = max((b[3] for b in page.get_text("blocks")), default=NOTE_MARGIN)
            box = pymupdf.Rect(
                NOTE_MARGIN, bottom + 12, page.rect.width - NOTE_MARGIN, page.rect.height - 20
            )
            spare = -1.0
            if box.height > 30:
                spare, _ = page.insert_htmlbox(box, html, scale_low=1)
            if spare < 0:
                page = doc.new_page(width=page.rect.width, height=page.rect.height)
                box = pymupdf.Rect(NOTE_MARGIN, NOTE_MARGIN, page.rect.width - NOTE_MARGIN, 400)
                page.insert_htmlbox(box, html)
            buf = io.BytesIO()
            doc.save(buf, garbage=4, deflate=True, clean=True)
        path.write_bytes(buf.getvalue())
        return True

    def all_text(self, path: Path) -> str:
        """Tekst wyciągnięty przez pdfplumber (niezależnie od PyMuPDF) + metadane."""
        texts: list[str] = []
        with pdfplumber.open(str(path)) as pdf:
            texts += [str(v) for v in (pdf.metadata or {}).values()]
            texts += [page.extract_text() or "" for page in pdf.pages]
        return "\n".join(texts)


def restore_pdf(data: bytes, sidecar: bytes, key: str) -> tuple[bytes, int]:
    """PDF eksportu z przywróconymi stronami z pliku szyfrogramu.

    Zwraca zawartość pliku i liczbę przywróconych obszarów. Nic nie zapisuje na dysku.
    Przypis dopisany do ostatniej strony znika, jeśli ta strona jest przywracana.
    """
    payload = image_reversible.open_payload(sidecar, key, data, SEALED_FORMAT, "file_sha256", "PDF")
    try:
        content = json.loads(payload.decode("utf-8"))
        pages = [int(n) for n in content["pages"]]
        areas = int(content["areas"])
        pdf = base64.b64decode(content["pdf"])
    except (ValueError, KeyError, TypeError, binascii.Error) as exc:
        raise image_reversible.ReversibleError("Plik szyfrogramu jest uszkodzony.") from exc
    with (
        pymupdf.open(stream=data, filetype="pdf") as doc,
        pymupdf.open(stream=pdf, filetype="pdf") as sealed,
    ):
        if sealed.page_count != len(pages) or any(not 0 <= n < doc.page_count for n in pages):
            raise image_reversible.ReversibleError("Plik szyfrogramu nie pasuje do tego PDF.")
        for i, n in enumerate(pages):
            doc.insert_pdf(sealed, from_page=i, to_page=i, start_at=n)
            doc.delete_page(n + 1)
        doc.set_metadata({})
        buf = io.BytesIO()
        doc.save(buf, garbage=4, deflate=True, clean=True)
    return buf.getvalue(), areas


def _draw_boxes(draw: ImageDraw.ImageDraw, boxes: list[Box], size: tuple[int, int]) -> None:
    """Zamalowuje ręczne prostokąty (ułamki obrazu) na obrazie strony lub klatki."""
    w, h = size
    for x0, y0, x1, y1 in boxes:
        draw.rectangle((x0 * w, y0 * h, x1 * w, y1 * h), fill=FILL)


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

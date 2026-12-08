"""DOCX: treść, tabele, pola tekstowe, nagłówki, stopki, przypisy i komentarze.

Pracujemy na XML (lxml), żeby objąć wszystkie akapity, także w tabelach zagnieżdżonych
i polach tekstowych. Zamiana tekstu zachowuje formatowanie: nowy tekst trafia do pierwszego
fragmentu (w:r) objętego zmianą, a pozostałe fragmenty w tym zakresie są czyszczone.
Śledzone zmiany są akceptowane, a autorzy komentarzy i metadane usuwane, bo też
zawierają dane osobowe.

Tryb „Czarne zacienienie”: maska to spacje niełamiące (U+00A0, są w każdej czcionce, Word ich
nie zwija ani nie łamie na nich wiersza) w osobnych fragmentach (w:r) z czarnym cieniowaniem
(w:shd fill=000000) i czarną czcionką; reszta tekstu zachowuje formatowanie.
"""

from __future__ import annotations

import copy
import difflib
import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import docx
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt
from lxml import etree

from app.documents.archive_limits import check_office_package
from app.documents.base import MARK, MASK, Box, DocumentHandler, Segment, Span

_PART_RE = re.compile(r"^/word/(document|header\d*|footer\d*|comments|footnotes|endnotes)\.xml$")
_PART_LABELS = {
    "document": "Treść",
    "header": "Nagłówek",
    "footer": "Stopka",
    "comments": "Komentarz",
    "footnotes": "Przypis",
    "endnotes": "Przypis końcowy",
}
W_P, W_T, W_TAB, W_BR, W_CR = qn("w:p"), qn("w:t"), qn("w:tab"), qn("w:br"), qn("w:cr")
W_TBL = qn("w:tbl")
W_R, W_RPR = qn("w:r"), qn("w:rPr")
# Kolejność elementów w:rPr wg schematu (Word odrzuca pliki z inną kolejnością).
_RPR_ORDER = (
    "rStyle rFonts b bCs i iCs caps smallCaps strike dstrike outline shadow emboss imprint "
    "noProof snapToGrid vanish webHidden color spacing w kern position sz szCs highlight u "
    "effect bdr shd fitText vertAlign rtl cs em lang eastAsianLayout specVanish oMath"
).split()
_MARKS = re.compile(f"({MARK}+)")
_XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"


@dataclass
class _Piece:
    element: Any  # w:t, w:tab, w:br lub w:cr
    text: str


# Części DOCX trzymane przez python-docx jako blob parsujemy jawnie bez encji zewnętrznych,
# DTD i sieci (XXE); python-docx dla swoich części używa parsera z resolve_entities=False.
_SAFE_PARSER = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)


def load_docx(path: Path) -> Any:
    """Otwiera DOCX po kontroli archiwum (bomba ZIP). Plik zamykamy sami także po błędzie
    parsowania (na Windows otwarty plik blokowałby usunięcie kopii roboczej)."""
    check_office_package(path)
    with open(path, "rb") as f:
        return docx.Document(f)


class _XmlPart:
    """Część pakietu DOCX z dostępem do drzewa XML (także dla części trzymanych jako blob)."""

    def __init__(self, part: Any) -> None:
        self.part = part
        self.key = str(part.partname).rsplit("/", 1)[1].removesuffix(".xml")
        self._has_element = hasattr(part, "_element")
        self.root = (
            part._element if self._has_element else etree.fromstring(part.blob, _SAFE_PARSER)
        )

    @property
    def label(self) -> str:
        return _PART_LABELS[re.sub(r"\d+$", "", self.key)]

    def save(self) -> None:
        if not self._has_element:
            self.part._blob = etree.tostring(
                self.root, xml_declaration=True, encoding="UTF-8", standalone=True
            )


def _parts(document: Any) -> list[_XmlPart]:
    parts = [
        _XmlPart(p) for p in document.part.package.iter_parts() if _PART_RE.match(str(p.partname))
    ]
    order = {"document": 0, "header": 1, "footer": 2, "footnotes": 3, "endnotes": 4, "comments": 5}
    return sorted(parts, key=lambda p: (order[re.sub(r"\d+$", "", p.key)], p.key))


def _accept_tracked_changes(root: Any) -> None:
    """Akceptuje śledzone zmiany: usuwa skasowany tekst, zostawia wstawiony."""
    for tag in ("w:del", "w:moveFrom"):
        for el in list(root.iter(qn(tag))):
            el.getparent().remove(el)
    for tag in ("w:ins", "w:moveTo"):
        for el in list(root.iter(qn(tag))):
            parent = el.getparent()
            index = parent.index(el)
            for child in list(el):
                parent.insert(index, child)
                index += 1
            parent.remove(el)
    for tag in (
        "w:rPrChange",
        "w:pPrChange",
        "w:sectPrChange",
        "w:tblPrChange",
        "w:trPrChange",
        "w:tcPrChange",
    ):
        for el in list(root.iter(qn(tag))):
            el.getparent().remove(el)


def _own_pieces(paragraph: Any) -> list[_Piece]:
    """Fragmenty tekstu akapitu, bez akapitów zagnieżdżonych (np. w polach tekstowych)."""
    pieces: list[_Piece] = []
    for el in paragraph.iter(W_T, W_TAB, W_BR, W_CR):
        owner = next(a for a in el.iterancestors(W_P))
        if owner is not paragraph:
            continue
        if el.tag == W_T:
            pieces.append(_Piece(el, el.text or ""))
        elif el.tag == W_TAB:
            pieces.append(_Piece(el, "\t"))
        else:
            pieces.append(_Piece(el, "\n"))
    return pieces


def _iter_paragraphs(part: _XmlPart) -> Iterator[tuple[str, str, Any, list[_Piece]]]:
    for index, paragraph in enumerate(part.root.iter(W_P)):
        pieces = _own_pieces(paragraph)
        in_table = any(True for _ in paragraph.iterancestors(W_TBL))
        where = f"{part.label}{', tabela' if in_table else ''}"
        yield f"{part.key}:{index}", f"{where}, akapit {index + 1}", paragraph, pieces


def _apply_span(pieces: list[_Piece], start: int, end: int, replacement: str) -> None:
    """Zamienia tekst [start, end) akapitu na replacement.

    Nowy tekst trafia do pierwszego fragmentu w:t w zakresie (zachowuje jego formatowanie),
    pozostałe fragmenty w zakresie są przycinane, a tabulatory i łamania w środku usuwane.
    """
    pos = 0
    inserted = False
    for piece in pieces:
        p_start, p_end = pos, pos + len(piece.text)
        pos = p_end
        if start == end:  # wstawienie
            hit = piece.element.tag == W_T and p_start <= start <= p_end
        else:
            hit = p_start < end and p_end > start
        if not hit:
            continue
        if piece.element.tag != W_T:
            if start <= p_start and p_end <= end:
                piece.element.getparent().remove(piece.element)
            continue
        local_start, local_end = max(start - p_start, 0), min(end - p_start, len(piece.text))
        text = piece.text
        piece.element.text = (
            text[:local_start] + ("" if inserted else replacement) + text[local_end:]
        )
        piece.element.set(_XML_SPACE, "preserve")
        inserted = True
        if start == end:
            break
    if not inserted and replacement:
        first_t = next((p for p in pieces if p.element.tag == W_T), None)
        if first_t is not None:
            first_t.element.text = (first_t.element.text or "") + replacement


def _apply(paragraph: Any, new: str) -> None:
    """Przekształca tekst akapitu w new, zmieniając tylko różniące się miejsca."""
    old = "".join(p.text for p in _own_pieces(paragraph))
    if old == new:
        return
    matcher = difflib.SequenceMatcher(a=old, b=new, autojunk=False)
    # Łączymy zmiany rozdzielone 1–2 wspólnymi znakami (np. maskowanie „J** K*****”),
    # żeby nie szatkować formatowania na pojedyncze litery.
    spans: list[list[int]] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        if spans and i1 - spans[-1][1] <= 2:
            spans[-1][1], spans[-1][3] = i2, j2
        else:
            spans.append([i1, i2, j1, j2])
    for i1, i2, j1, j2 in reversed(spans):
        _apply_span(_own_pieces(paragraph), i1, i2, new[j1:j2])


def _set_rpr(rpr: Any, name: str, attrs: dict[str, str]) -> None:
    """Ustawia element właściwości fragmentu w miejscu zgodnym z kolejnością schematu."""
    tag = qn(f"w:{name}")
    for old in rpr.findall(tag):
        rpr.remove(old)
    el = OxmlElement(f"w:{name}")
    for key, value in attrs.items():
        el.set(qn(f"w:{key}"), value)
    rank = _RPR_ORDER.index(name)
    for i, child in enumerate(rpr):
        local = etree.QName(child).localname
        if local not in _RPR_ORDER or _RPR_ORDER.index(local) > rank:
            rpr.insert(i, el)
            return
    rpr.append(el)


def _new_run(template: Any, shaded: bool) -> Any:
    """Pusty fragment z właściwościami `template` (kopia); zacieniony: czarne tło i czcionka."""
    run = OxmlElement("w:r")
    for key, value in template.attrib.items():
        run.set(key, value)
    old = template.find(W_RPR)
    rpr = copy.deepcopy(old) if old is not None else None
    if shaded:
        if rpr is None:
            rpr = OxmlElement("w:rPr")
        for name in ("highlight", "vanish"):
            for el in rpr.findall(qn(f"w:{name}")):
                rpr.remove(el)
        _set_rpr(rpr, "color", {"val": "000000"})
        _set_rpr(rpr, "shd", {"val": "clear", "color": "auto", "fill": "000000"})
    if rpr is not None:
        run.append(rpr)
    return run


def _split_run(run: Any) -> list[Any]:
    """Nowe fragmenty w miejsce `run`: maski osobno (spacje niełamiące, zacienione),
    reszta bez zmian."""
    pieces: list[tuple[bool, Any]] = []  # (zacieniony, nowy fragment)

    def target(shaded: bool) -> Any:
        if not pieces or pieces[-1][0] != shaded:
            pieces.append((shaded, _new_run(run, shaded)))
        return pieces[-1][1]

    for child in list(run):
        if child.tag == W_RPR:
            continue
        if child.tag == W_T and MARK in (child.text or ""):
            for part in _MARKS.split(child.text or ""):
                if not part:
                    continue
                masked = part[0] == MARK
                t = OxmlElement("w:t")
                t.text = MASK * len(part) if masked else part
                t.set(_XML_SPACE, "preserve")
                target(masked).append(t)
        else:
            target(False).append(child)
    return [new for _, new in pieces]


def _shade_blocks(root: Any) -> None:
    """Dzieli fragmenty (w:r) ze znacznikami maski tak, by zacienienie miało własny fragment
    ze spacjami niełamiącymi, czarnym cieniowaniem i czcionką. Inne elementy fragmentu
    zostają w kolejności."""
    for run in list(root.iter(W_R)):
        if not any(MARK in (t.text or "") for t in run.findall(W_T)):
            continue
        parent = run.getparent()
        index = parent.index(run)
        for offset, new in enumerate(_split_run(run)):
            parent.insert(index + offset, new)
        parent.remove(run)


def _scrub_metadata(document: Any, parts: list[_XmlPart]) -> None:
    props = document.core_properties
    for name in (
        "author",
        "last_modified_by",
        "title",
        "subject",
        "keywords",
        "comments",
        "category",
        "identifier",
        "content_status",
        "version",
    ):
        setattr(props, name, "")
    for part in parts:
        for el in part.root.iter():
            for attr in (qn("w:author"), qn("w:initials")):
                if attr in el.attrib:
                    el.set(attr, "")
    # Właściwości niestandardowe i lista osób (people.xml) – usuwamy powiązania.
    package_rels = document.part.package.rels
    for r_id, rel in list(package_rels.items()):
        if rel.reltype == RT.CUSTOM_PROPERTIES:
            del package_rels[r_id]
    for r_id, rel in list(document.part.rels.items()):
        if rel.reltype.endswith("/people"):
            del document.part.rels[r_id]


class DocxHandler(DocumentHandler):
    extensions = (".docx",)

    def _open(self, source: Path) -> tuple[Any, list[_XmlPart]]:
        document = load_docx(source)
        parts = _parts(document)
        for part in parts:
            _accept_tracked_changes(part.root)
        return document, parts

    def extract(self, source: Path) -> list[Segment]:
        _, parts = self._open(source)
        segments = []
        for part in parts:
            for seg_id, location, _, pieces in _iter_paragraphs(part):
                text = "".join(p.text for p in pieces)
                if text.strip():
                    segments.append(Segment(seg_id, location, text))
        return segments

    def write(self, source: Path, target: Path, replacements: dict[str, str]) -> None:
        self._write(source, target, replacements, blackout=False)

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
        self._write(source, target, replacements, blackout=blackout)
        return {}

    def _write(
        self, source: Path, target: Path, replacements: dict[str, str], *, blackout: bool
    ) -> None:
        document, parts = self._open(source)
        for part in parts:
            for seg_id, _, paragraph, _ in _iter_paragraphs(part):
                if seg_id in replacements:
                    _apply(paragraph, replacements[seg_id])
            if blackout:
                _shade_blocks(part.root)
        _scrub_metadata(document, parts)
        for part in parts:
            part.save()
        document.save(str(target))

    def append_note(self, path: Path, lines: list[str]) -> bool:
        document = load_docx(path)
        for i, line in enumerate(lines):
            paragraph = document.add_paragraph()
            if i == 0:
                paragraph.paragraph_format.space_before = Pt(18)
            run = paragraph.add_run(line)
            run.font.size = Pt(9)
            run.italic = True
        document.save(str(path))
        return True

    def all_text(self, path: Path) -> str:
        document = load_docx(path)
        texts = [
            "".join(t.text or "" for t in p.root.iter(W_T, qn("w:delText")))
            for p in _parts(document)
        ]
        props = document.core_properties
        texts += [
            props.author or "",
            props.last_modified_by or "",
            props.title or "",
            props.subject or "",
            props.keywords or "",
            props.comments or "",
        ]
        return "\n".join(texts)

"""XML (np. akt.xml w standardzie EDAP i metadane.xml z paczek Legislatora).

Segmentem jest element z własnym tekstem (tekst elementu + „ogony” dzieci). Puste elementy
wewnątrz tekstu (np. <nbsp/>) są traktowane jak spacja i zostają na miejscu. Analizowane są
też wartości atrybutów opisowych (np. imie="…" nazwisko="…" w <podpis>), z pominięciem
identyfikatorów, skrótów i wartości technicznych.

Podpis elektroniczny XMLDSig/XAdES jest usuwany przy eksporcie: zawiera dane podpisującego
i certyfikat, a po anonimizacji i tak byłby nieważny.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from lxml import etree

from app.documents.base import DocumentHandler, Segment

DSIG = "http://www.w3.org/2000/09/xmldsig#"
XADES = ("http://uri.etsi.org/01903/v1.3.2#", "http://uri.etsi.org/01903/v1.4.1#")
_GUID = re.compile(r"^\{?[0-9A-Fa-f]{8}(-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}\}?$")
_TECH_VALUE = re.compile(r"^[\d\s.,:/+\-TZ]*$")  # liczby, daty, godziny
_TECH_ATTRS = {"id", "hash", "typ", "nr", "par", "href", "uri", "lang", "wersja", "version"}
_FLAGS = {"tak", "nie", "true", "false", "yes", "no"}
_ENUM = re.compile(r"^[a-z]+(-[a-z]+)*$")
_INLINE_SPACE = " "


def _parser() -> etree.XMLParser:
    return etree.XMLParser(
        resolve_entities=False, no_network=True, load_dtd=False, remove_blank_text=False
    )


def _local(tag: Any) -> str:
    return etree.QName(tag).localname if isinstance(tag, str) else ""


def _is_signature(el: Any) -> bool:
    return isinstance(el.tag, str) and etree.QName(el).namespace in (DSIG, *XADES)


def _elements(root: Any) -> list[Any]:
    """Elementy dokumentu bez poddrzew podpisu (kolejność stała między odczytem i zapisem)."""
    out: list[Any] = []

    def walk(el: Any) -> None:
        if _is_signature(el):
            return
        out.append(el)
        for child in el:
            if isinstance(child.tag, str):
                walk(child)

    walk(root)
    return out


def _technical(value: str) -> bool:
    """Wartości bez danych osobowych: flagi, liczby, daty, GUID-y, skróty."""
    v = value.strip()
    return (
        not v
        or v.lower() in _FLAGS
        or bool(_GUID.match(v))
        or bool(_TECH_VALUE.match(v))
        or (len(v) > 40 and " " not in v)  # skróty, base64
        or sum(c.isalpha() for c in v) < 2
    )


def _descriptive_attr(name: str, value: str) -> bool:
    v = value.strip()
    return (
        _local(name).lower() not in _TECH_ATTRS
        and not _technical(v)
        and not _ENUM.match(v)  # np. wyrownanie="do-prawej", status="uchwalony"
    )


@dataclass
class _Piece:
    el: Any
    kind: str  # "text", "tail" albo "space" (pusty element w tekście, tylko do odczytu)

    @property
    def value(self) -> str:
        if self.kind == "space":
            return _INLINE_SPACE
        return (self.el.text if self.kind == "text" else self.el.tail) or ""

    def set(self, value: str) -> None:
        if self.kind == "text":
            self.el.text = value
        elif self.kind == "tail":
            self.el.tail = value


def _pieces(el: Any) -> list[_Piece]:
    pieces = [_Piece(el, "text")]
    for child in el:
        if not isinstance(child.tag, str):  # komentarz / instrukcja: tylko ogon
            pieces.append(_Piece(child, "tail"))
            continue
        if _is_signature(child):
            pieces.append(_Piece(child, "tail"))
            continue
        if len(child) == 0 and not (child.text or "").strip():
            pieces.append(_Piece(child, "space"))
        pieces.append(_Piece(child, "tail"))
    return pieces


def _has_text(pieces: list[_Piece]) -> bool:
    return any(p.kind != "space" and p.value.strip() for p in pieces)


def _apply(pieces: list[_Piece], new: str) -> None:
    """Zastępuje tekst segmentu; zmiany trafiają do pierwszego zapisywalnego fragmentu."""
    old = "".join(p.value for p in pieces)
    if old == new:
        return
    matcher = difflib.SequenceMatcher(a=old, b=new, autojunk=False)
    ops = [op for op in matcher.get_opcodes() if op[0] != "equal"]
    for _, i1, i2, j1, j2 in reversed(ops):
        pos, inserted = 0, False
        for p in pieces:
            p_start, p_end = pos, pos + len(p.value)
            pos = p_end
            hit = (p_start <= i1 <= p_end) if i1 == i2 else (p_start < i2 and p_end > i1)
            if not hit or p.kind == "space":
                continue
            text = p.value
            a, b = max(i1 - p_start, 0), min(i2 - p_start, len(text))
            p.set(text[:a] + ("" if inserted else new[j1:j2]) + text[b:])
            inserted = True
            if i1 == i2:
                break
        if not inserted and new[j1:j2]:
            writable = next(p for p in pieces if p.kind != "space")
            writable.set(writable.value + new[j1:j2])


class XmlHandler(DocumentHandler):
    extensions = (".xml",)

    def _segments(self, root: Any) -> list[tuple[Segment, Any]]:
        out: list[tuple[Segment, Any]] = []
        for i, el in enumerate(_elements(root)):
            name = _local(el.tag)
            pieces = _pieces(el)
            text = "".join(p.value for p in pieces)
            if _has_text(pieces) and not _technical(text):
                out.append((Segment(f"e{i}", f"<{name}>", text), pieces))
            for attr, value in el.attrib.items():
                if _descriptive_attr(attr, value):
                    seg = Segment(f"e{i}@{attr}", f"<{name}> {_local(attr)}=", value)
                    out.append((seg, (el, attr)))
        return out

    def _parse(self, source: Path) -> Any:
        return etree.parse(str(source), _parser())

    def extract(self, source: Path) -> list[Segment]:
        return [seg for seg, _ in self._segments(self._parse(source).getroot())]

    def warnings(self, source: Path) -> list[str]:
        root = self._parse(source).getroot()
        if any(_is_signature(el) for el in root.iter()):
            return ["Plik ma podpis elektroniczny. W eksporcie zostanie usunięty."]
        return []

    def write(self, source: Path, target: Path, replacements: dict[str, str]) -> None:
        tree = self._parse(source)
        root = tree.getroot()
        for seg, ref in self._segments(root):
            new = replacements.get(seg.id)
            if new is None or new == seg.text:
                continue
            if isinstance(ref, tuple):
                el, attr = ref
                el.set(attr, new)
            else:
                _apply(ref, new)
        for sig in [el for el in root.iter() if _is_signature(el)]:
            parent = sig.getparent()
            if parent is not None and not _is_signature(parent):
                if sig.tail:
                    prev = sig.getprevious()
                    if prev is not None:
                        prev.tail = (prev.tail or "") + sig.tail
                    else:
                        parent.text = (parent.text or "") + sig.tail
                parent.remove(sig)
        tree.write(str(target), xml_declaration=True, encoding="utf-8")

    def all_text(self, path: Path) -> str:
        root = self._parse(path).getroot()
        texts: list[str] = []
        for el in root.iter():
            if isinstance(el.tag, str):
                texts += [el.text or "", el.tail or "", *el.attrib.values()]
            else:
                texts.append(el.tail or "")
        return "\n".join(t for t in texts if t)

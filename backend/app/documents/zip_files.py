"""Archiwa ZIP/ZIPX (np. eksport z Legislatora).

Każdy obsługiwany plik w archiwum jest anonimizowany przez własną obsługę formatu.
Pliki nieobsługiwane NIE trafiają do eksportu (nie kopiujemy niczego bez anonimizacji)
i są wymienione w uwagach. Nazwy plików i folderów też są analizowane.

Bezpieczeństwo: członków archiwum nie rozpakowujemy pod ich nazwami (pliki tymczasowe
mają nazwy numeryczne w katalogu roboczym), więc zip-slip nie jest możliwy; dodatkowo
pomijamy ścieżki absolutne i z „..”, limitujemy liczbę plików, rozmiar po rozpakowaniu
i stopień kompresji, a archiwów zagnieżdżonych nie otwieramy.

Paczka z Legislatora (próbka od właściciela, 28.11.2026): zwykły ZIP z kompresją Deflate;
akt.pdf, uzasadnienie.pdf, załączniki PDF, akt.xml (EDAP, z podpisem XAdES), metadane.xml,
Content/LegalAct.dat (pakiet DOCX z edytora) i Properties/*.xml. Inne metody ZIPX
(Deflate64, PPMd, Zstandard, XZ, JPEG, WavPack) i szyfrowanie dają czytelny błąd.
"""

from __future__ import annotations

import io
import re
import tempfile
import zipfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path, PurePosixPath

from app.documents.base import Box, DocumentHandler, Segment, Span, UnsupportedFormatError

MAX_MEMBERS = 2000
MAX_TOTAL_SIZE = 1024 * 1024 * 1024  # 1 GB po rozpakowaniu
MAX_RATIO = 200  # podejrzanie wysoka kompresja (bomba ZIP) dla dużych plików
RATIO_MIN_SIZE = 10 * 1024 * 1024
NOTE_MEMBER = "wylaczenie_jawnosci.txt"
LEGISLATOR_CONTENT = "Content/LegalAct.dat"

SUPPORTED_METHODS = {
    zipfile.ZIP_STORED,
    zipfile.ZIP_DEFLATED,
    zipfile.ZIP_BZIP2,
    zipfile.ZIP_LZMA,
}
METHOD_NAMES = {
    9: "Deflate64",
    93: "Zstandard",
    95: "XZ",
    96: "JPEG",
    97: "WavPack",
    98: "PPMd",
    99: "AES (szyfrowanie)",
}
_INVALID_NAME = re.compile(r'[\\:"|?*\x00-\x1f]')
_SEP = "/"


def _safe_name(name: str) -> bool:
    path = PurePosixPath(name.replace("\\", "/"))
    return not (name.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", name)) and (
        ".." not in path.parts
    )


def _clean_name_text(text: str) -> str:
    """Nazwa po anonimizacji musi być poprawną ścieżką Windows (np. <PERSON> → [PERSON])."""
    text = text.replace("<", "[").replace(">", "]")
    parts = [_INVALID_NAME.sub("_", p).strip(" .") or "_" for p in text.split(_SEP)]
    return _SEP.join(parts)


class ZipHandler(DocumentHandler):
    extensions = (".zipx", ".zip")

    def __init__(self, inner: Callable[[str], DocumentHandler | None]) -> None:
        # inner: obsługa formatu po rozszerzeniu (None = nieobsługiwany); bez archiwów.
        self._inner = inner

    # --- odczyt -------------------------------------------------------------------
    def _check(self, zf: zipfile.ZipFile) -> None:
        infos = zf.infolist()
        if len(infos) > MAX_MEMBERS:
            raise UnsupportedFormatError(f"Archiwum ma ponad {MAX_MEMBERS} plików.")
        total = 0
        for info in infos:
            if info.flag_bits & 0x1:
                raise UnsupportedFormatError(
                    "Archiwum jest zaszyfrowane hasłem. Rozpakuj je i wczytaj pliki osobno."
                )
            if info.compress_type not in SUPPORTED_METHODS and not info.is_dir():
                method = METHOD_NAMES.get(info.compress_type, f"nr {info.compress_type}")
                raise UnsupportedFormatError(
                    f"Archiwum używa metody kompresji {method}, której aplikacja jeszcze "
                    "nie obsługuje. Prześlij przykładowy plik, żeby dodać tę metodę."
                )
            total += info.file_size
            if info.file_size > RATIO_MIN_SIZE and info.file_size > MAX_RATIO * max(
                info.compress_size, 1
            ):
                raise UnsupportedFormatError("Archiwum wygląda na uszkodzone (bomba ZIP).")
        if total > MAX_TOTAL_SIZE:
            raise UnsupportedFormatError("Archiwum po rozpakowaniu przekracza 1 GB.")

    def _handler(self, zf: zipfile.ZipFile, info: zipfile.ZipInfo) -> DocumentHandler | None:
        handler = self._inner(info.filename)
        if handler is None and info.filename.lower().endswith(".dat"):
            # Legislator: Content/LegalAct.dat to pakiet DOCX z treścią edytora.
            try:
                with zf.open(info) as f, zipfile.ZipFile(io.BytesIO(f.read())) as inner:
                    if "word/document.xml" in inner.namelist():
                        handler = self._inner("x.docx")
            except (zipfile.BadZipFile, OSError, ValueError):
                handler = None
        return handler

    @staticmethod
    def is_legislator(zf: zipfile.ZipFile) -> bool:
        names = set(zf.namelist())
        return "akt.xml" in names and (
            LEGISLATOR_CONTENT in names or any(n.startswith("Properties/") for n in names)
        )

    @staticmethod
    def _legislator_role(names: set[str], name: str) -> str | None:
        """Paczka Legislatora → dokumenty do publikacji (decyzja właściciela 28.11.2026).

        Zwraca nazwę pliku w eksporcie albo None dla plików technicznych (pomijane).
        """
        if name == LEGISLATOR_CONTENT:
            return "akt.docx"
        if name == "akt.xml" and LEGISLATOR_CONTENT not in names:
            return "akt.xml"
        if "/" not in name and name.lower().endswith((".pdf", ".docx")):
            return name
        return None

    def _members(
        self, zf: zipfile.ZipFile
    ) -> Iterator[tuple[int, zipfile.ZipInfo, DocumentHandler]]:
        legislator = self.is_legislator(zf)
        for i, info in enumerate(zf.infolist()):
            if info.is_dir() or not _safe_name(info.filename):
                continue
            if legislator and self._legislator_role(set(zf.namelist()), info.filename) is None:
                continue
            handler = self._handler(zf, info)
            if handler is not None:
                yield i, info, handler

    def export_suffix(self, source: Path) -> str | None:
        with self._open(source) as (zf, _):
            return ".zip" if self.is_legislator(zf) else None

    @contextmanager
    def _open(self, source: Path) -> Iterator[tuple[zipfile.ZipFile, Path]]:
        try:
            zf = zipfile.ZipFile(source)
        except zipfile.BadZipFile as exc:
            raise UnsupportedFormatError("Plik nie jest poprawnym archiwum ZIP/ZIPX.") from exc
        with zf, tempfile.TemporaryDirectory(dir=source.parent, prefix="zip") as tmp:
            self._check(zf)
            yield zf, Path(tmp)

    @staticmethod
    def _extract(zf: zipfile.ZipFile, i: int, info: zipfile.ZipInfo, tmp: Path) -> Path:
        path = tmp / f"{i}{PurePosixPath(info.filename).suffix.lower()}"
        with zf.open(info) as src, path.open("wb") as dst:
            dst.write(src.read())
        return path

    @staticmethod
    def _name_text(info: zipfile.ZipInfo) -> str:
        name = info.filename.replace("\\", "/")
        suffix = PurePosixPath(name).suffix
        return name[: len(name) - len(suffix)] if suffix else name

    def extract(self, source: Path) -> list[Segment]:
        segments: list[Segment] = []
        with self._open(source) as (zf, tmp):
            legislator = self.is_legislator(zf)
            for i, info, handler in self._members(zf):
                path = self._extract(zf, i, info, tmp)
                try:
                    inner = handler.extract(path)
                except Exception:  # noqa: BLE001, S112 – uszkodzony: pomijamy (opis w uwagach)
                    continue
                label = info.filename
                if legislator:
                    label = self._legislator_role(set(zf.namelist()), info.filename) or label
                else:
                    segments.append(
                        Segment(f"{i}/name", f"{label}: nazwa pliku", self._name_text(info))
                    )
                for seg in inner:
                    segments.append(Segment(f"{i}/{seg.id}", f"{label}: {seg.location}", seg.text))
        return segments

    def warnings(self, source: Path) -> list[str]:
        out: list[str] = []
        with self._open(source) as (zf, tmp):
            legislator = self.is_legislator(zf)
            if legislator:
                out.append(
                    "Paczka z Legislatora: eksport zawiera dokumenty do publikacji (akt jako "
                    "DOCX, PDF-y). Pliki techniczne (akt.xml, metadane.xml, Properties/…) "
                    "i podpis elektroniczny są pomijane."
                )
            for i, info in enumerate(zf.infolist()):
                if info.is_dir():
                    continue
                if legislator and self._legislator_role(set(zf.namelist()), info.filename) is None:
                    continue
                handler = self._handler(zf, info) if _safe_name(info.filename) else None
                if not _safe_name(info.filename):
                    out.append(f"Pominięto plik o niebezpiecznej ścieżce: {info.filename}")
                elif handler is None:
                    out.append(
                        f"Pominięto (format nieobsługiwany, nie trafi do eksportu): {info.filename}"
                    )
                else:
                    path = self._extract(zf, i, info, tmp)
                    try:
                        handler.extract(path)
                        out += [f"{info.filename}: {w}" for w in handler.warnings(path)]
                    except Exception as exc:  # noqa: BLE001
                        out.append(
                            f"Pominięto (nie udało się odczytać, nie trafi do eksportu): "
                            f"{info.filename} – {exc}"
                        )
        return out

    # --- zapis --------------------------------------------------------------------
    def _rewrite(
        self,
        source: Path,
        target: Path,
        member: Callable[[int, zipfile.ZipInfo, DocumentHandler, Path, Path], str],
        extra: Callable[[], dict[str, str]] | None = None,
    ) -> None:
        used: set[str] = set()
        with (
            self._open(source) as (zf, tmp),
            zipfile.ZipFile(target, "x", zipfile.ZIP_DEFLATED) as out,
        ):
            for i, info, handler in self._members(zf):
                src = self._extract(zf, i, info, tmp)
                dst = src.with_name(f"out{src.name}")
                try:
                    name = member(i, info, handler, src, dst)
                except Exception:  # noqa: BLE001, S112 – nie zapisujemy nieprzetworzonego pliku
                    continue
                base, n = name, 2
                while name.lower() in used:
                    p = PurePosixPath(base)
                    name = str(p.with_name(f"{p.stem} ({n}){p.suffix}"))
                    n += 1
                used.add(name.lower())
                out.write(dst, name)
            for name, text in (extra() if extra else {}).items():
                out.writestr(name, "﻿" + text)

    def write(self, source: Path, target: Path, replacements: dict[str, str]) -> None:
        self.write_spans(source, target, replacements, {})

    def write_spans(
        self,
        source: Path,
        target: Path,
        replacements: dict[str, str],
        spans: dict[str, list[Span]],
        regions: dict[int, list[Box]] | None = None,  # archiwum nie ma podglądu stron
    ) -> dict[str, str]:
        layers: dict[str, str] = {}

        def member(
            i: int, info: zipfile.ZipInfo, handler: DocumentHandler, src: Path, dst: Path
        ) -> str:
            prefix = f"{i}/"
            inner = {
                k[len(prefix) :]: v
                for k, v in replacements.items()
                if k.startswith(prefix) and k != f"{i}/name"
            }
            inner_spans = {k[len(prefix) :]: v for k, v in spans.items() if k.startswith(prefix)}
            if inner_spans or not inner:
                # bez zmian też przez write_spans: PDF zwraca warstwy OCR stron skanu
                added = handler.write_spans(src, dst, inner, inner_spans)
                layers.update({prefix + k: v for k, v in added.items()})
            else:
                handler.write(src, dst, inner)  # zawsze: czyści też metadane
            fixed = self._legislator_role(names, info.filename) if legislator else None
            name = fixed or info.filename.replace("\\", "/")
            new_name = None if fixed else replacements.get(f"{i}/name")
            if new_name is not None:
                name = _clean_name_text(new_name) + PurePosixPath(name).suffix
            return name

        with zipfile.ZipFile(source) as zf:
            legislator, names = self.is_legislator(zf), set(zf.namelist())
        self._rewrite(source, target, member)
        return layers

    def append_note(self, path: Path, lines: list[str]) -> bool:
        missing: list[bool] = []

        def member(
            i: int, info: zipfile.ZipInfo, handler: DocumentHandler, src: Path, dst: Path
        ) -> str:
            dst.write_bytes(src.read_bytes())
            if not handler.append_note(dst, lines):
                missing.append(True)
            return info.filename  # eksport ma już docelowe nazwy

        def extra() -> dict[str, str]:
            return {NOTE_MEMBER: "\r\n".join(lines) + "\r\n"} if missing else {}

        tmp_target = path.with_name(f"{path.stem}.note{path.suffix}")
        self._rewrite(path, tmp_target, member, extra)
        tmp_target.replace(path)
        return True

    def all_text(self, path: Path) -> str:
        texts: list[str] = []
        with self._open(path) as (zf, tmp):
            for info in zf.infolist():
                texts.append(info.filename)
            for i, info, handler in self._members(zf):
                try:
                    texts.append(handler.all_text(self._extract(zf, i, info, tmp)))
                except Exception:  # noqa: BLE001, S112
                    continue
        return "\n".join(texts)


__all__ = ["ZipHandler"]

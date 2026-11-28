"""Archiwa ZIP/ZIPX (np. eksport z Legislatora).

Każdy obsługiwany plik w archiwum jest anonimizowany przez własną obsługę formatu.
Pliki nieobsługiwane NIE trafiają do eksportu (nie kopiujemy niczego bez anonimizacji)
i są wymienione w uwagach. Nazwy plików i folderów też są analizowane.

Bezpieczeństwo: członków archiwum nie rozpakowujemy pod ich nazwami (pliki tymczasowe
mają nazwy numeryczne w katalogu roboczym), więc zip-slip nie jest możliwy; dodatkowo
pomijamy ścieżki absolutne i z „..”, limitujemy liczbę plików, rozmiar po rozpakowaniu
i stopień kompresji, a archiwów zagnieżdżonych nie otwieramy.

UWAGA: brak próbki z Legislatora (28.11.2026). Obsługiwane metody kompresji to te
z biblioteki standardowej (bez kompresji, Deflate, BZIP2, LZMA). Inne metody ZIPX
(Deflate64, PPMd, Zstandard, XZ, JPEG, WavPack) i szyfrowanie dają czytelny błąd.
"""

from __future__ import annotations

import re
import tempfile
import zipfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path, PurePosixPath

from app.documents.base import DocumentHandler, Segment, UnsupportedFormatError

MAX_MEMBERS = 2000
MAX_TOTAL_SIZE = 1024 * 1024 * 1024  # 1 GB po rozpakowaniu
MAX_RATIO = 200  # podejrzanie wysoka kompresja (bomba ZIP) dla dużych plików
RATIO_MIN_SIZE = 10 * 1024 * 1024
NOTE_MEMBER = "wylaczenie_jawnosci.txt"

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

    def _members(
        self, zf: zipfile.ZipFile
    ) -> Iterator[tuple[int, zipfile.ZipInfo, DocumentHandler]]:
        for i, info in enumerate(zf.infolist()):
            if info.is_dir() or not _safe_name(info.filename):
                continue
            handler = self._inner(info.filename)
            if handler is not None:
                yield i, info, handler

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
            for i, info, handler in self._members(zf):
                label = info.filename
                segments.append(
                    Segment(f"{i}/name", f"{label}: nazwa pliku", self._name_text(info))
                )
                path = self._extract(zf, i, info, tmp)
                for seg in handler.extract(path):
                    segments.append(Segment(f"{i}/{seg.id}", f"{label}: {seg.location}", seg.text))
        return segments

    def warnings(self, source: Path) -> list[str]:
        out: list[str] = []
        with self._open(source) as (zf, _):
            for info in zf.infolist():
                if info.is_dir():
                    continue
                if not _safe_name(info.filename):
                    out.append(f"Pominięto plik o niebezpiecznej ścieżce: {info.filename}")
                elif self._inner(info.filename) is None:
                    out.append(
                        f"Pominięto (format nieobsługiwany, nie trafi do eksportu): {info.filename}"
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
                name = member(i, info, handler, src, dst)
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
        def member(
            i: int, info: zipfile.ZipInfo, handler: DocumentHandler, src: Path, dst: Path
        ) -> str:
            prefix = f"{i}/"
            inner = {
                k[len(prefix) :]: v
                for k, v in replacements.items()
                if k.startswith(prefix) and k != f"{i}/name"
            }
            handler.write(src, dst, inner)  # zawsze: czyści też metadane
            name = info.filename.replace("\\", "/")
            new_name = replacements.get(f"{i}/name")
            if new_name is not None:
                name = _clean_name_text(new_name) + PurePosixPath(name).suffix
            return name

        self._rewrite(source, target, member)

    def append_note(self, path: Path, lines: list[str]) -> bool:
        missing: list[bool] = []

        def member(
            i: int, info: zipfile.ZipInfo, handler: DocumentHandler, src: Path, dst: Path
        ) -> str:
            dst.write_bytes(src.read_bytes())
            if not handler.append_note(dst, lines):
                missing.append(True)
            return info.filename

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
                texts.append(handler.all_text(self._extract(zf, i, info, tmp)))
        return "\n".join(texts)


__all__ = ["ZipHandler"]

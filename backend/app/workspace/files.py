"""Bezpieczne operacje na plikach: suma kontrolna, odczyt tylko do odczytu, unikalne nazwy."""

from __future__ import annotations

import hashlib
import os
import shutil
import stat
from pathlib import Path

EXPORT_SUFFIX = "_zanonimizowany"


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:  # tylko odczyt
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def copy_read_only(source: Path, target: Path) -> None:
    """Kopiuje plik (czytając źródło tylko do odczytu) i oznacza kopię jako tylko do odczytu."""
    with source.open("rb") as src, target.open("xb") as dst:
        shutil.copyfileobj(src, dst)
    make_read_only(target)


def make_read_only(path: Path) -> None:
    path.chmod(stat.S_IREAD | stat.S_IRGRP)


def unique_path(directory: Path, filename: str) -> Path:
    """Ścieżka, która jeszcze nie istnieje: „nazwa.ext”, „nazwa (2).ext”, „nazwa (3).ext”…"""
    candidate = directory / filename
    stem, suffix = Path(filename).stem, Path(filename).suffix
    n = 2
    while candidate.exists():
        candidate = directory / f"{stem} ({n}){suffix}"
        n += 1
    return candidate


def export_name(original_name: str) -> str:
    p = Path(original_name)
    return f"{p.stem}{EXPORT_SUFFIX}{p.suffix}"


def same_or_inside(path: Path, folder: Path) -> bool:
    """Czy path to folder lub leży wewnątrz niego (po rozwinięciu ścieżek)."""
    path, folder = path.resolve(), folder.resolve()
    return path == folder or folder in path.parents


def is_same_file(a: Path, b: Path) -> bool:
    try:
        return a.exists() and b.exists() and os.path.samefile(a, b)
    except OSError:
        return a.resolve() == b.resolve()


def remove_tree(path: Path) -> None:
    """Usuwa katalog roboczy (także pliki tylko do odczytu)."""

    def _onerror(func, p, _exc):  # type: ignore[no-untyped-def]
        Path(p).chmod(stat.S_IWRITE | stat.S_IREAD)
        func(p)

    if path.exists():
        shutil.rmtree(path, onexc=_onerror)

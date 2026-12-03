"""Limity dla plików będących archiwami ZIP: ZIP/ZIPX oraz pakiety Office (DOCX, XLSX).

DOCX i XLSX to też archiwa ZIP, a python-docx i openpyxl rozpakowują części do pamięci bez
ograniczeń. Spreparowany plik (bomba ZIP: kilka MB, po rozpakowaniu gigabajty) mógłby
wyczerpać pamięć stanowiska albo serwera. Dlatego przed otwarciem przez bibliotekę
sprawdzamy nagłówki archiwum: liczbę części, łączny rozmiar po rozpakowaniu i stopień
kompresji dużych części.

Zadeklarowanych rozmiarów można użyć, bo ``zipfile`` nie odda więcej danych, niż deklaruje
nagłówek (a przy niezgodności sumy CRC zgłasza błąd).
"""

from __future__ import annotations

import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import IO

from app.documents.base import UnsupportedFormatError

MB = 1024 * 1024


@dataclass(frozen=True)
class ArchiveLimits:
    max_members: int
    max_total: int  # bajty po rozpakowaniu
    max_ratio: int  # rozpakowany / skompresowany, dla części większych niż ratio_min_size
    ratio_min_size: int

    def describe_total(self) -> str:
        return f"{self.max_total // MB} MB" if self.max_total < 1024 * MB else "1 GB"


# Archiwa ZIP/ZIPX (paczki z Legislatora, wsadowo).
ZIP_LIMITS = ArchiveLimits(
    max_members=2000, max_total=1024 * MB, max_ratio=200, ratio_min_size=10 * MB
)
# Pakiety DOCX/XLSX: całość trafia do pamięci; tekst XML kompresuje się typowo 5–20 razy,
# powtarzalne arkusze do ok. 100 razy.
OFFICE_LIMITS = ArchiveLimits(
    max_members=10000, max_total=512 * MB, max_ratio=200, ratio_min_size=10 * MB
)


def check_zip(zf: zipfile.ZipFile, limits: ArchiveLimits) -> None:
    """Zgłasza UnsupportedFormatError, gdy archiwum przekracza limity."""
    infos = zf.infolist()
    if len(infos) > limits.max_members:
        raise UnsupportedFormatError(f"Archiwum ma ponad {limits.max_members} plików.")
    total = 0
    for info in infos:
        total += info.file_size
        if info.file_size > limits.ratio_min_size and info.file_size > limits.max_ratio * max(
            info.compress_size, 1
        ):
            raise UnsupportedFormatError("Plik wygląda na uszkodzony (bomba ZIP).")
    if total > limits.max_total:
        raise UnsupportedFormatError(f"Plik po rozpakowaniu przekracza {limits.describe_total()}.")


def check_office_package(source: Path | str | IO[bytes]) -> None:
    """Kontrola pakietu DOCX/XLSX przed otwarciem przez python-docx lub openpyxl."""
    try:
        with zipfile.ZipFile(source) as zf:
            check_zip(zf, OFFICE_LIMITS)
    except zipfile.BadZipFile as exc:
        raise UnsupportedFormatError(
            "Plik jest uszkodzony albo nie jest dokumentem pakietu Office."
        ) from exc

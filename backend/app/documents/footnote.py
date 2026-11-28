"""Przypis o wyłączeniu jawności (art. 8 ust. 5 i art. 5 UDIP).

Decyzja właściciela (28.11.2026): przypis UDIP zawiera tylko osobę dokonującą wyłączenia
i podstawę prawną. Obok można dodać przypis własny wpisany ręcznie przez użytkownika.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

UDIP = (
    "ustawy z dnia 6 września 2001 r. o dostępie do informacji publicznej "
    "(Dz. U. z 2022 r. poz. 902)"
)
Basis = Literal["privacy", "business", "statutory"]


class NoteOptions(BaseModel):
    """Ustawienia przypisu przy eksporcie. Wszystko wyłączone = brak przypisu."""

    udip: bool = False
    basis: Basis = "privacy"
    person: str = Field(default="", max_length=200)
    # dla art. 5 ust. 1, np. „tajemnica skarbowa”
    secret_name: str = Field(default="", max_length=300)
    custom_text: str = Field(default="", max_length=4000)


class NoteError(ValueError):
    """Niekompletne ustawienia przypisu."""


def basis_text(opts: NoteOptions) -> str:
    if opts.basis == "business":
        return f"art. 5 ust. 2 {UDIP} – tajemnica przedsiębiorcy"
    if opts.basis == "statutory":
        secret = opts.secret_name.strip() or "tajemnica ustawowo chroniona"
        return f"art. 5 ust. 1 {UDIP} – {secret}"
    return f"art. 5 ust. 2 {UDIP} – prywatność osoby fizycznej"


def render_note(opts: NoteOptions | None) -> list[str]:
    """Linie przypisu do dopisania w eksporcie (pusta lista = bez przypisu)."""
    if opts is None:
        return []
    lines: list[str] = []
    if opts.udip:
        person = " ".join(opts.person.split())
        if not person:
            raise NoteError("Podaj imię i nazwisko osoby dokonującej wyłączenia jawności.")
        lines.append(
            f"Wyłączenia jawności dokonał(a): {person}. Podstawa prawna: {basis_text(opts)}."
        )
    lines += [line.strip() for line in opts.custom_text.splitlines() if line.strip()]
    return lines


def note_file_name(original_filename: str) -> str:
    return f"{Path(original_filename).stem}_wylaczenie_jawnosci.txt"

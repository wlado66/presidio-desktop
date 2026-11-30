"""Dane tabelaryczne: wynik analizy kolumn i reguły kolumna → operator.

Zapisywane tylko w stan.json pliku roboczego (podgląd zawiera dane osobowe).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.profiles.schemas import OperatorConfig

PREVIEW_ROWS = 20


class ColumnInfo(BaseModel):
    index: int  # numer kolumny od 0
    name: str  # nagłówek z pierwszego wiersza
    entity: str | None = None  # proponowany typ danych osobowych
    source: Literal["values", "header"] | None = None  # skąd propozycja
    share: float = 0.0  # odsetek niepustych komórek z wykryciem
    filled: int = 0  # liczba niepustych komórek


class TableInfo(BaseModel):
    index: int  # numer arkusza (CSV: 0)
    sheet: str
    rows: int  # wiersze danych (bez nagłówka)
    columns: list[ColumnInfo]
    preview: list[list[str]] = Field(default_factory=list)  # pierwsze wiersze danych


class ColumnRule(BaseModel):
    table: int = Field(ge=0)
    column: int = Field(ge=0)
    entity: str = Field(min_length=1, max_length=64)
    operator: OperatorConfig = Field(default_factory=OperatorConfig)


class PhraseRule(BaseModel):
    """Fragment zaznaczony ręcznie w podglądzie tabeli: anonimizowany w każdej komórce.

    Dopasowanie całych słów z zachowaniem wielkości liter (jak powtórzenia w dokumentach).
    """

    text: str = Field(min_length=1, max_length=500)
    entity: str = Field(min_length=1, max_length=64)
    operator: OperatorConfig = Field(default_factory=OperatorConfig)


class TablesState(BaseModel):
    profile_id: int | None = None
    tables: list[TableInfo] = Field(default_factory=list)
    rules: list[ColumnRule] = Field(default_factory=list)
    phrases: list[PhraseRule] = Field(default_factory=list)

"""Dane tabelaryczne (CSV, XLSX) przez presidio-structured.

- Wykrywanie kolumn: ``PandasAnalysisBuilder`` z naszym silnikiem i parametrami profilu,
  uzupełnione o podpowiedzi z nagłówków (np. „PESEL”, „Nazwisko”).
- Anonimizacja: ``StructuredEngine`` z mapowaniem kolumna → operator. Każda kolumna dostaje
  własny „typ” (``COLUMN_<n>``), żeby różne kolumny tego samego typu mogły mieć różne operatory.
- Zapis: wartości wracają do oryginalnego pliku (XLSX zachowuje formatowanie, CSV separator
  i kodowanie). Wiersz nagłówka i kolumny bez reguły pozostają bez zmian.
"""

from __future__ import annotations

import csv
import re
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime, time
from pathlib import Path
from typing import Any

import openpyxl
from pandas import DataFrame
from presidio_analyzer import AnalyzerEngine, PatternRecognizer, RecognizerResult
from presidio_anonymizer import AnonymizerEngine
from presidio_anonymizer.entities import OperatorConfig as PresidioOperator
from presidio_structured import PandasAnalysisBuilder, StructuredAnalysis, StructuredEngine

from app.documents.text_files import CsvHandler
from app.documents.xlsx_files import clear_metadata
from app.profiles.schemas import ProfileData
from app.tables.models import PREVIEW_ROWS, ColumnInfo, ColumnRule, PhraseRule, TableInfo
from app.text.service import DENY_LIST_ENTITY, operator_config, profile_entities

TABLE_EXTENSIONS = (".csv", ".xlsx")
SAMPLE_ROWS = 300  # tyle wierszy analizujemy przy wykrywaniu typu kolumny
MIN_COLUMN_SHARE = 0.2  # kolumna jest proponowana, gdy wykrycie ma co najmniej 20% komórek

# Podpowiedzi z nagłówków (bez polskich znaków, małymi literami).
HEADER_HINTS: list[tuple[str, str]] = [
    (r"pesel", "PL_PESEL"),
    (r"\bnip\b", "PL_NIP"),
    (r"regon", "PL_REGON"),
    (r"\bkrs\b", "PL_KRS"),
    (r"e-?mail|poczta", "EMAIL_ADDRESS"),
    (r"telefon|\btel\b|komork|phone", "PHONE_NUMBER"),
    (r"dowod|seria i numer", "PL_ID_CARD"),
    (r"paszport|passport", "PL_PASSPORT"),
    (r"prawo jazdy|prawa jazdy", "PL_DRIVER_LICENSE"),
    (r"rachun|konto|\bnrb\b|iban", "PL_NRB"),
    (r"rejestrac", "PL_VEHICLE_REGISTRATION"),
    (r"kod pocztowy", "PL_POSTAL_CODE"),
    (r"imie|nazwisk|osoba|wnioskodaw|pracownik|name", "PERSON"),
    (r"adres|ulica|miejscowosc|miasto|address|city", "LOCATION"),
    (r"data urodzenia|birth", "DATE_TIME"),
]

# Nagłówki kolumn z danymi jawnymi (sygnatury, daty i kwoty spraw): bez propozycji
# anonimizacji, nawet jeśli wartości przypominają datę lub telefon („WO.1431.1.2026”).
PUBLIC_HEADERS = (
    r"^(l\.? ?p\.?|nr|lp)$|znak sprawy|nr sprawy|numer sprawy|sygnatur|kwota|wartosc|cena"
    r"|data wplywu|data rejestracji|data zalatwienia|termin|status"
)


class TableError(Exception):
    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


@dataclass
class Table:
    index: int
    sheet: str
    header_row: int  # numer wiersza nagłówka (od 0)
    header: list[str]
    rows: list[list[str]]  # wiersze danych jako tekst, wyrównane do liczby kolumn


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower()).replace("ł", "l")
    return "".join(c for c in text if not unicodedata.combining(c))


def cell_text(value: Any) -> str:
    """Tekst komórki tak, jak widzi go użytkownik. Formuły traktujemy jak puste."""
    if value is None or isinstance(value, bool):
        return ""
    if isinstance(value, str):
        return "" if value.startswith("=") else value
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M") if value.time() != time() else f"{value:%Y-%m-%d}"
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def _make_table(index: int, sheet: str, raw: list[list[str]]) -> Table:
    first = next((i for i, r in enumerate(raw) if any(v.strip() for v in r)), None)
    if first is None:
        return Table(index, sheet, 0, [], [])
    width = max(len(r) for r in raw[first:])
    header = [v.strip() for v in raw[first]] + [""] * (width - len(raw[first]))
    header = [h or f"Kolumna {i + 1}" for i, h in enumerate(header)]
    rows = [r + [""] * (width - len(r)) for r in raw[first + 1 :]]
    return Table(index, sheet, first, header, rows)


def read_tables(path: Path) -> list[Table]:
    ext = path.suffix.lower()
    if ext == ".csv":
        rows, _, _ = CsvHandler()._read(path)
        return [_make_table(0, path.stem, rows)]
    if ext == ".xlsx":
        wb = openpyxl.load_workbook(path)
        return [
            _make_table(
                i,
                ws.title,
                [
                    [cell_text(v) for v in r]
                    for r in ws.iter_rows(min_row=1, min_col=1, values_only=True)
                ],
            )
            for i, ws in enumerate(wb.worksheets)
        ]
    raise TableError("Dane tabelaryczne: obsługiwane są pliki CSV i XLSX.", 415)


# --- wykrywanie kolumn ---------------------------------------------------------------
class _ProfileAnalysisBuilder(PandasAnalysisBuilder):
    """PandasAnalysisBuilder, który analizuje komórki z parametrami profilu."""

    def __init__(self, analyzer: AnalyzerEngine, profile: ProfileData) -> None:
        super().__init__(analyzer=analyzer, analyzer_score_threshold=profile.score_threshold)
        entities = profile_entities(analyzer, profile)
        ad_hoc = []
        if profile.deny_list:
            ad_hoc.append(
                PatternRecognizer(
                    supported_entity=DENY_LIST_ENTITY,
                    deny_list=profile.deny_list,
                    supported_language=profile.language,
                    name="DenyListRecognizer",
                )
            )
            if entities is not None:
                entities.append(DENY_LIST_ENTITY)
        self.kwargs: dict[str, Any] = {
            "entities": entities,
            "score_threshold": profile.score_threshold,
            "ad_hoc_recognizers": ad_hoc or None,
            "context": profile.context or None,
            "allow_list": profile.allow_list or None,
            "allow_list_match": profile.allow_list_match,
        }

    def _batch_analyze_df(
        self, df: DataFrame, language: str
    ) -> dict[str, list[list[RecognizerResult]]]:
        return {
            column: list(
                self.batch_analyzer.analyze_iterator(
                    list(df[column]), language=language, batch_size=50, **self.kwargs
                )
            )
            for column in df.columns
        }


def _key(index: int) -> str:
    return f"c{index}"


def _header_hint(name: str, allowed: set[str] | None) -> str | None:
    plain = _plain(name)
    for pattern, entity in HEADER_HINTS:
        if re.search(pattern, plain) and (allowed is None or entity in allowed):
            return entity
    return None


def analyze_table(analyzer: AnalyzerEngine, table: Table, profile: ProfileData) -> TableInfo:
    listed = profile_entities(analyzer, profile)
    allowed = set(listed) if listed is not None else None
    sample = table.rows[:SAMPLE_ROWS]
    columns = [ColumnInfo(index=i, name=name) for i, name in enumerate(table.header)]
    for col in columns:
        col.filled = sum(1 for r in table.rows if r[col.index].strip())

    if sample and columns:
        df = DataFrame({_key(c.index): [r[c.index] for r in sample] for c in columns})
        builder = _ProfileAnalysisBuilder(analyzer, profile)
        per_column = builder._batch_analyze_df(df, profile.language)
        for col in columns:
            results = per_column[_key(col.index)]
            filled = [
                res
                for res, value in zip(results, df[_key(col.index)], strict=True)
                if value.strip()
            ]
            if not filled:
                continue
            col.share = round(sum(1 for res in filled if res) / len(filled), 3)
            if any(filled) and col.share >= MIN_COLUMN_SHARE:
                best = builder._find_entity_based_on_strategy(filled, "most_common", 0.5)
                col.entity, col.source = best.entity_type, "values"

    for col in columns:
        if re.search(PUBLIC_HEADERS, _plain(col.name)):
            col.entity, col.source = None, "header"
            continue
        if col.entity is None and col.filled:
            hint = _header_hint(col.name, allowed)
            if hint:
                col.entity, col.source = hint, "header"

    return TableInfo(
        index=table.index,
        sheet=table.sheet,
        rows=len(table.rows),
        columns=columns,
        preview=[r for r in table.rows[:PREVIEW_ROWS]],
    )


def default_rules(tables: list[TableInfo], profile: ProfileData) -> list[ColumnRule]:
    rules = []
    for t in tables:
        for c in t.columns:
            if c.entity:
                op = profile.operators.get(c.entity, profile.default_operator)
                if op.type != "keep":
                    rules.append(
                        ColumnRule(table=t.index, column=c.index, entity=c.entity, operator=op)
                    )
    return rules


# --- anonimizacja --------------------------------------------------------------------
def validate_rules(rules: list[ColumnRule], tables: list[Table] | list[TableInfo]) -> None:
    widths = {t.index: len(t.header) if isinstance(t, Table) else len(t.columns) for t in tables}
    seen = set()
    for r in rules:
        if r.table not in widths or r.column >= widths[r.table]:
            raise TableError("Reguła wskazuje nieistniejącą kolumnę.", 422)
        if (r.table, r.column) in seen:
            raise TableError("Kolumna ma więcej niż jedną regułę.", 422)
        seen.add((r.table, r.column))


def phrase_pattern(phrases: list[PhraseRule]) -> re.Pattern[str] | None:
    """Wyrażenie dla ręcznych fraz: całe słowa, dłuższe frazy najpierw."""
    texts = sorted({p.text for p in phrases if p.operator.type != "keep"}, key=len, reverse=True)
    if not texts:
        return None
    return re.compile(r"(?<!\w)(" + "|".join(re.escape(t) for t in texts) + r")(?!\w)")


def _apply_phrases(
    rows: list[list[str]],
    original: list[list[str]],
    phrases: list[PhraseRule],
    encryption_key: str | None,
) -> None:
    """Anonimizuje ręczne frazy w komórkach, których nie zmieniły reguły kolumn."""
    pattern = phrase_pattern(phrases)
    if pattern is None:
        return
    by_text = {p.text: p for p in phrases}
    engine = AnonymizerEngine()  # type: ignore[no-untyped-call]
    try:
        operators = {}
        for p in phrases:
            op = operator_config(p.operator, encryption_key)
            if op.operator_name == "replace" and "new_value" not in op.params:
                op.params["new_value"] = f"<{p.entity}>"
            operators[f"PHRASE_{p.entity}"] = op
    except ValueError as exc:
        raise TableError(str(exc), 422) from exc
    for row, before in zip(rows, original, strict=True):
        for c, value in enumerate(row):
            if value != before[c] or not value:
                continue  # komórka zmieniona przez regułę kolumny
            found = [
                RecognizerResult(f"PHRASE_{by_text[m.group(1)].entity}", m.start(), m.end(), 1.0)
                for m in pattern.finditer(value)
            ]
            if found:
                row[c] = engine.anonymize(value, found, operators).text  # type: ignore[arg-type]


def anonymize_rows(
    table: Table,
    rules: list[ColumnRule],
    encryption_key: str | None,
    limit: int | None = None,
    phrases: list[PhraseRule] | None = None,
) -> list[list[str]]:
    """Zanonimizowane wiersze danych (pierwsze ``limit``) według reguł dla tej tabeli
    i ręcznych fraz (`phrases`, we wszystkich komórkach)."""
    rows = table.rows if limit is None else table.rows[:limit]
    result = _column_rows(table, rules, encryption_key, rows)
    _apply_phrases(result, [list(r) for r in rows], phrases or [], encryption_key)
    return result


def _column_rows(
    table: Table, rules: list[ColumnRule], encryption_key: str | None, rows: list[list[str]]
) -> list[list[str]]:
    mine = [r for r in rules if r.table == table.index and r.operator.type != "keep"]
    if not mine or not rows:
        return [list(r) for r in rows]
    df = DataFrame({_key(r.column): [row[r.column] for row in rows] for r in mine})
    mapping = {_key(r.column): f"COLUMN_{r.column}" for r in mine}
    try:
        operators: dict[str, PresidioOperator] = {}
        for r in mine:
            op = operator_config(r.operator, encryption_key)
            if op.operator_name == "replace" and "new_value" not in op.params:
                op.params["entity_type"] = r.entity  # „<PL_PESEL>” jak w tekście
            operators[f"COLUMN_{r.column}"] = op
        out = StructuredEngine().anonymize(
            df.copy(), StructuredAnalysis(entity_mapping=mapping), operators
        )
    except ValueError as exc:
        raise TableError(str(exc), 422) from exc
    result = [list(r) for r in rows]
    for r in mine:
        column = list(out[_key(r.column)])
        for i, row in enumerate(result):
            if row[r.column].strip():  # puste komórki zostają puste
                row[r.column] = str(column[i])
    return result


def protected_values(
    tables: list[Table], rules: list[ColumnRule], phrases: list[PhraseRule] | None = None
) -> set[str]:
    values: set[str] = {p.text for p in phrases or [] if p.operator.type != "keep"}
    by_index = {t.index: t for t in tables}
    for r in rules:
        if r.operator.type == "keep":
            continue
        for row in by_index[r.table].rows:
            if len(row[r.column].strip()) >= 3:
                values.add(row[r.column].strip())
    return values


def _changed_cells(
    tables: list[Table],
    rules: list[ColumnRule],
    encryption_key: str | None,
    phrases: list[PhraseRule] | None = None,
) -> Iterator[tuple[Table, int, int, str]]:
    """(tabela, wiersz w pliku, kolumna, nowa wartość) dla zmienionych komórek."""
    for t in tables:
        new_rows = anonymize_rows(t, rules, encryption_key, phrases=phrases)
        for i, (old, new) in enumerate(zip(t.rows, new_rows, strict=True)):
            for c, (a, b) in enumerate(zip(old, new, strict=True)):
                if a != b:
                    yield t, t.header_row + 1 + i, c, b


def write_tables(
    source: Path,
    target: Path,
    rules: list[ColumnRule],
    encryption_key: str | None,
    phrases: list[PhraseRule] | None = None,
) -> set[str]:
    """Zapisuje zanonimizowaną kopię; zwraca wartości, które nie mogą zostać w wyniku."""
    tables = read_tables(source)
    validate_rules(rules, tables)
    changes = list(_changed_cells(tables, rules, encryption_key, phrases))
    if source.suffix.lower() == ".csv":
        rows, dialect, enc = CsvHandler()._read(source)
        for _, r, c, value in changes:
            rows[r][c] = value
        with target.open("x", encoding=enc, newline="") as f:
            csv.writer(f, dialect).writerows(rows)
    else:
        wb = openpyxl.load_workbook(source)
        for t, r, c, value in changes:
            wb.worksheets[t.index].cell(row=r + 1, column=c + 1, value=value)
        for ws in wb.worksheets:  # komentarze mogą zawierać dane osobowe
            for row in ws.iter_rows():
                for cell in row:
                    cell.comment = None
        clear_metadata(wb)
        with target.open("xb") as f:
            wb.save(f)
    return protected_values(tables, rules, phrases)

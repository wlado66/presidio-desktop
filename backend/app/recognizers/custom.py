"""Ustawienia rozpoznawaczy (ekran Rozpoznawacze): wyłączone wbudowane i własne.

Ustawienia dotyczą całej aplikacji (w trybie serwerowym zmienia je administrator).
Są zapisane w bazie i trzymane w pamięci procesu jako niezmienna migawka (`current()`),
którą analiza czyta przy każdym wywołaniu; po zmianie w bazie trzeba wywołać `reload()`.

Własny rozpoznawacz to `PatternRecognizer` Presidio: wzorce (wyrażenia regularne z wynikiem
pewności), lista słów zawsze wykrywanych i słowa kontekstowe podnoszące pewność.
"""

from __future__ import annotations

import re
import threading
from dataclasses import dataclass, field
from typing import Literal

from presidio_analyzer import Pattern, PatternRecognizer
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.regex_safety import UnsafeRegexError, ensure_safe_regex
from app.db.models import CustomRecognizer, DisabledRecognizer

# Flagi, z którymi Presidio stosuje wzorce (AnalyzerEngine.analyze, regex_flags).
REGEX_FLAGS = re.DOTALL | re.MULTILINE | re.IGNORECASE
ENTITY_TYPE = re.compile(r"^[A-Z][A-Z0-9_]{1,49}$")
MAX_PATTERNS = 20
MAX_DENY = 5000
MAX_CONTEXT = 100


class RecognizerError(ValueError):
    def __init__(self, message: str, status: int = 422) -> None:
        super().__init__(message)
        self.status = status


class PatternDef(BaseModel):
    name: str = Field(default="wzorzec", min_length=1, max_length=60)
    regex: str = Field(min_length=1, max_length=500)
    score: float = Field(default=0.6, gt=0.0, le=1.0)

    @field_validator("regex")
    @classmethod
    def _compiles(cls, v: str) -> str:
        try:
            compiled = re.compile(v, REGEX_FLAGS)
        except re.error as exc:
            raise ValueError(f"Niepoprawne wyrażenie regularne: {exc}") from exc
        if compiled.match(""):
            raise ValueError("Wyrażenie regularne nie może pasować do pustego tekstu.")
        return v


def _clean(values: list[str]) -> list[str]:
    seen: list[str] = []
    for value in values:
        v = value.strip()
        if v and v not in seen:
            seen.append(v)
    return seen


class CustomRecognizerData(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    entity_type: str
    language: Literal["pl", "en"] = "pl"
    patterns: list[PatternDef] = Field(default_factory=list, max_length=MAX_PATTERNS)
    deny_list: list[str] = Field(default_factory=list, max_length=MAX_DENY)
    context: list[str] = Field(default_factory=list, max_length=MAX_CONTEXT)
    case_sensitive: bool = False
    enabled: bool = True

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        return v.strip()

    @field_validator("entity_type")
    @classmethod
    def _entity(cls, v: str) -> str:
        v = v.strip().upper()
        if not ENTITY_TYPE.match(v):
            raise ValueError(
                "Typ danych: wielkie litery, cyfry i podkreślenia (2–50 znaków), "
                "na początku litera, np. NR_SPRAWY."
            )
        return v

    @field_validator("deny_list", "context")
    @classmethod
    def _lists(cls, v: list[str]) -> list[str]:
        return _clean(v)

    @model_validator(mode="after")
    def _something(self) -> CustomRecognizerData:
        if not self.name:
            raise ValueError("Podaj nazwę rozpoznawacza.")
        if not self.patterns and not self.deny_list:
            raise ValueError("Dodaj co najmniej jeden wzorzec albo słowo do listy.")
        if self.case_sensitive:
            for p in self.patterns:
                try:
                    re.compile(f"(?-i:{p.regex})", REGEX_FLAGS)
                except re.error as exc:
                    raise ValueError(
                        f"Wzorzec „{p.name}” nie działa z rozróżnianiem wielkości liter: {exc}"
                    ) from exc
        return self


class CustomRecognizerOut(CustomRecognizerData):
    id: int


def build(data: CustomRecognizerData, name: str | None = None) -> PatternRecognizer:
    """Rozpoznawacz Presidio z definicji. Wielkość liter: wzorzec w grupie `(?-i:…)`,
    bo Presidio stosuje wszystkie wzorce z flagą IGNORECASE."""
    patterns = [
        Pattern(
            name=p.name,
            regex=f"(?-i:{p.regex})" if data.case_sensitive else p.regex,
            score=p.score,
        )
        for p in data.patterns
    ]
    deny = data.deny_list
    if deny and data.case_sensitive:  # lista słów też ma uwzględniać wielkość liter
        words = "|".join(re.escape(w) for w in deny)
        patterns.append(
            Pattern(
                name="lista słów", regex=rf"(?-i:(?:^|(?<=\W))(?:{words})(?:$|(?=\W)))", score=1.0
            )
        )
        deny = []
    return PatternRecognizer(
        supported_entity=data.entity_type,
        name=name or data.name,
        supported_language=data.language,
        patterns=patterns,
        deny_list=deny,
        context=data.context,
    )


@dataclass(frozen=True)
class RecognizerConfig:
    disabled: frozenset[str] = frozenset()
    custom: tuple[CustomRecognizerOut, ...] = ()
    built: tuple[PatternRecognizer, ...] = field(default=(), compare=False)

    def active_custom(self, language: str) -> list[tuple[CustomRecognizerOut, PatternRecognizer]]:
        return [
            (c, r)
            for c, r in zip(self.custom, self.built, strict=True)
            if c.enabled and c.language == language
        ]

    def custom_entities(self, language: str) -> list[str]:
        return sorted({c.entity_type for c, _ in self.active_custom(language)})


_lock = threading.Lock()
_current = RecognizerConfig()


def current() -> RecognizerConfig:
    return _current


def set_current(config: RecognizerConfig) -> None:
    global _current
    with _lock:
        _current = config


def make_config(disabled: set[str], custom: list[CustomRecognizerOut]) -> RecognizerConfig:
    return RecognizerConfig(
        disabled=frozenset(disabled),
        custom=tuple(custom),
        built=tuple(build(c) for c in custom),
    )


# --- baza -------------------------------------------------------------------------------
def list_custom(session: Session) -> list[CustomRecognizerOut]:
    rows = session.scalars(select(CustomRecognizer).order_by(CustomRecognizer.name)).all()
    return [CustomRecognizerOut(id=r.id, **r.data) for r in rows]


def disabled_names(session: Session) -> set[str]:
    return set(session.scalars(select(DisabledRecognizer.name)).all())


def reload(session: Session) -> RecognizerConfig:
    config = make_config(disabled_names(session), list_custom(session))
    set_current(config)
    return config


def set_enabled(session: Session, name: str, enabled: bool) -> None:
    row = session.get(DisabledRecognizer, name)
    if enabled and row is not None:
        session.delete(row)
    elif not enabled and row is None:
        session.add(DisabledRecognizer(name=name))
    session.commit()
    reload(session)


def _check_name(
    session: Session, data: CustomRecognizerData, builtin: set[str], own_id: int | None
) -> None:
    if data.name in builtin:
        raise RecognizerError("Taką nazwę ma rozpoznawacz wbudowany. Wybierz inną.", 409)
    other = session.scalar(select(CustomRecognizer).where(CustomRecognizer.name == data.name))
    if other is not None and other.id != own_id:
        raise RecognizerError("Rozpoznawacz o tej nazwie już istnieje.", 409)


def check_safe(data: CustomRecognizerData) -> None:
    """Każdy wzorzec musi działać szybko także na długim tekście (ReDoS). Sprawdzamy przy
    zapisie i przed testem na żywo, a nie przy wczytywaniu z bazy."""
    for p in data.patterns:
        try:
            ensure_safe_regex(f"(?-i:{p.regex})" if data.case_sensitive else p.regex)
        except UnsafeRegexError as exc:
            raise RecognizerError(f"Wzorzec „{p.name}”: {exc}", 422) from exc


def create(session: Session, data: CustomRecognizerData, builtin: set[str]) -> CustomRecognizerOut:
    check_safe(data)
    _check_name(session, data, builtin, None)
    row = CustomRecognizer(name=data.name, data=data.model_dump())
    session.add(row)
    session.commit()
    reload(session)
    return CustomRecognizerOut(id=row.id, **row.data)


def update(
    session: Session, rec_id: int, data: CustomRecognizerData, builtin: set[str]
) -> CustomRecognizerOut:
    row = session.get(CustomRecognizer, rec_id)
    if row is None:
        raise RecognizerError("Nie ma takiego rozpoznawacza.", 404)
    check_safe(data)
    _check_name(session, data, builtin, rec_id)
    row.name = data.name
    row.data = data.model_dump()
    session.commit()
    reload(session)
    return CustomRecognizerOut(id=row.id, **row.data)


def delete(session: Session, rec_id: int) -> None:
    row = session.get(CustomRecognizer, rec_id)
    if row is None:
        raise RecognizerError("Nie ma takiego rozpoznawacza.", 404)
    session.delete(row)
    session.commit()
    reload(session)

"""Analiza i anonimizacja tekstu według profilu."""

from __future__ import annotations

import re
from typing import Any

from presidio_analyzer import AnalyzerEngine, EntityRecognizer, PatternRecognizer, RecognizerResult
from presidio_anonymizer import AnonymizerEngine
from presidio_anonymizer.entities import OperatorConfig as PresidioOperator
from pydantic import BaseModel, Field

from app.profiles.schemas import OperatorConfig, ProfileData
from app.recognizers import custom as recognizer_settings
from app.recognizers.pl.special import SPECIAL_CATEGORY_ENTITIES

DENY_LIST_ENTITY = "DENY_LIST"


class Explanation(BaseModel):
    recognizer: str
    pattern_name: str | None = None
    original_score: float
    score_context_improvement: float = 0.0
    supportive_context_word: str = ""
    validation_result: bool | None = None
    textual_explanation: str | None = None


class Detection(BaseModel):
    entity_type: str
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    score: float = Field(default=1.0, ge=0.0, le=1.0)
    text: str | None = None
    explanation: Explanation | None = None
    manual: bool = False
    # odznaczone w przeglądzie: zostaje na liście, ale nie jest anonimizowane
    excluded: bool = False


def active(detections: list[Detection]) -> list[Detection]:
    """Wykrycia zaznaczone w przeglądzie (te, które trafiają do anonimizacji)."""
    return [d for d in detections if not d.excluded]


class AnonymizedItem(BaseModel):
    entity_type: str
    start: int
    end: int
    operator: str
    text: str


class AnonymizeResult(BaseModel):
    text: str
    items: list[AnonymizedItem]


def profile_entities(analyzer: AnalyzerEngine, profile: ProfileData) -> list[str] | None:
    """Typy do wykrywania wg profilu (None = wszystkie), z grupą danych z art. 9 RODO."""
    if profile.entities is None:
        if profile.special_categories:
            return None
        supported = analyzer.get_supported_entities(language=profile.language)
        return [e for e in supported if e not in SPECIAL_CATEGORY_ENTITIES]
    entities = [e for e in profile.entities if e not in SPECIAL_CATEGORY_ENTITIES]
    if profile.special_categories:
        available = set(analyzer.get_supported_entities(language=profile.language))
        entities += [e for e in SPECIAL_CATEGORY_ENTITIES if e in available]
    return entities


def analyze(analyzer: AnalyzerEngine, text: str, profile: ProfileData) -> list[Detection]:
    """Analiza wg profilu i ustawień ekranu Rozpoznawacze (wyłączone wbudowane, własne)."""
    config = recognizer_settings.current()
    ad_hoc: list[EntityRecognizer] = []
    entities = profile_entities(analyzer, profile)
    custom = config.active_custom(profile.language)
    builtin_types = (
        set(analyzer.get_supported_entities(language=profile.language)) if custom else set()
    )
    for data, recognizer in custom:
        # Nowy typ danych działa w każdym profilu; typ wbudowany (np. dodatkowy wzorzec
        # PESEL) tylko tam, gdzie profil ten typ wykrywa.
        if entities is not None and data.entity_type in builtin_types:
            if data.entity_type not in entities:
                continue
        elif entities is not None and data.entity_type not in entities:
            entities.append(data.entity_type)
        ad_hoc.append(recognizer)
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

    results = analyzer.analyze(
        text=text,
        language=profile.language,
        entities=entities,
        score_threshold=profile.score_threshold,
        return_decision_process=profile.return_decision_process,
        ad_hoc_recognizers=ad_hoc or None,
        context=profile.context or None,
        allow_list=profile.allow_list or None,
        allow_list_match=profile.allow_list_match,
    )
    if config.disabled:
        results = [r for r in results if recognizer_name(r) not in config.disabled]
    results = _drop_abbreviations(_drop_contained(results), text)
    results = sorted(results, key=lambda r: (r.start, -r.end))
    return [_to_detection(r, text) for r in results]


def recognizer_name(result: RecognizerResult) -> str | None:
    meta = result.recognition_metadata or {}
    name = meta.get(RecognizerResult.RECOGNIZER_NAME_KEY)
    return str(name) if name is not None else None


# Typy „miękkie” (model NER, daty, telefony): fragment wewnątrz dłuższego wykrycia innego
# rozpoznawacza (np. „2019” w numerze aktu DE-BE-2019-4412, „nowak” w loginie
# CORP\k.kowalska-nowak, cyfry w identyfikatorze GA) jest usuwany bez względu na wynik.
SOFT_TYPES = frozenset(
    {
        "PERSON",
        "LOCATION",
        "ORGANIZATION",
        "NRP",
        "DATE_TIME",
        "PHONE_NUMBER",
        "URL",
        "PL_POSTAL_CODE",
        "PL_REGON",
        "PL_KRS",
        "PL_VEHICLE_REGISTRATION",
        "UUID",
    }
)
# Typy ogólne: przy tym samym zakresie ustępują konkretnemu typowi (np. numer seryjny).
GENERIC_TYPES = frozenset({"DOCUMENT_NUMBER"})


def _covers(o: RecognizerResult, r: RecognizerResult) -> bool:
    """Czy wykrycie o zastępuje wykrycie r (r leży w całości w o)."""
    if o is r or not (o.start <= r.start and r.end <= o.end):
        return False
    if (o.end - o.start) == (r.end - r.start):  # ten sam zakres, różne typy
        return (r.entity_type in GENERIC_TYPES and o.entity_type not in GENERIC_TYPES) or (
            r.entity_type in SOFT_TYPES and o.entity_type not in SOFT_TYPES
        )
    return (
        o.score >= r.score
        or o.entity_type == r.entity_type
        or (r.entity_type in SOFT_TYPES and o.entity_type not in SOFT_TYPES)
    )


def _drop_contained(results: list[RecognizerResult]) -> list[RecognizerResult]:
    """Usuwa wykrycia leżące w całości wewnątrz innego, dłuższego wykrycia.

    Presidio zostawia nakładające się wyniki różnych typów, np. fragment numeru rachunku
    rozpoznany też jako karta płatnicza lub data, albo domenę w adresie e-mail jako URL.
    Fragment usuwamy, gdy dłuższe wykrycie ma nie mniejszą pewność, jest tego samego typu
    (np. „Metformin” w „Metformin 500 mg”) albo gdy fragment jest typu „miękkiego”
    (SOFT_TYPES), a dłuższe wykrycie nie.
    """
    kept = []
    for r in results:
        covered = any(_covers(o, r) for o in results)
        if not covered:
            kept.append(r)
    return kept


NER_TYPES = frozenset({"PERSON", "LOCATION", "ORGANIZATION", "NRP"})
# Skróty, w których model NER widzi osobę lub miejsce: „S.A.”, „Sp. z o.o.”, „dr n. med.”…
_ABBREVIATION = re.compile(r"(?:[A-ZŁŚŻŹĆa-ząćęłńóśźż]{1,4}\.\s?){1,4}(?:[a-ząćęłńóśźż]{1,4}\.?)?")


def _is_abbreviation(value: str) -> bool:
    """Krótki skrót z kropkami (do 3 liter na człon), np. „A.”, „n.”, „S.A.”, „n. med.”."""
    stripped = value.strip()
    if not stripped:
        return True
    letters = re.sub(r"[\s.]", "", stripped)
    if len(letters) <= 2 and not any(c.isdigit() for c in letters):
        return True  # pojedyncza litera lub inicjał bez nazwiska nie jest osobą ani miejscem
    return "." in stripped and _ABBREVIATION.fullmatch(stripped) is not None


def _drop_abbreviations(results: list[RecognizerResult], text: str) -> list[RecognizerResult]:
    """Odrzuca wykrycia NER (osoba, miejsce, organizacja), które są tylko skrótem."""
    return [
        r
        for r in results
        if not (r.entity_type in NER_TYPES and _is_abbreviation(text[r.start : r.end]))
    ]


def _to_detection(result: RecognizerResult, text: str) -> Detection:
    explanation = None
    if result.analysis_explanation is not None:
        e = result.analysis_explanation
        explanation = Explanation(
            recognizer=e.recognizer,
            pattern_name=e.pattern_name,
            original_score=e.original_score,
            score_context_improvement=e.score_context_improvement or 0.0,
            supportive_context_word=e.supportive_context_word or "",
            validation_result=e.validation_result,
            textual_explanation=e.textual_explanation,
        )
    return Detection(
        entity_type=result.entity_type,
        start=result.start,
        end=result.end,
        score=round(result.score, 4),
        text=text[result.start : result.end],
        explanation=explanation,
    )


def operator_config(config: OperatorConfig, encryption_key: str | None) -> PresidioOperator:
    params: dict[str, Any] = dict(config.params)
    if config.type == "encrypt":
        if not encryption_key:
            raise ValueError("Operator „szyfrowanie” wymaga podania klucza.")
        params["key"] = encryption_key
    if config.type == "replace" and not params.get("new_value"):
        params.pop("new_value", None)
    return PresidioOperator(config.type, params)


def anonymize(
    anonymizer: AnonymizerEngine,
    text: str,
    detections: list[Detection],
    profile: ProfileData,
    encryption_key: str | None = None,
) -> AnonymizeResult:
    for d in detections:
        if d.end > len(text) or d.start >= d.end:
            raise ValueError("Zakres wykrycia wykracza poza tekst.")
    detections = active(detections)
    operators = {"DEFAULT": operator_config(profile.default_operator, encryption_key)}
    for entity, config in profile.operators.items():
        operators[entity] = operator_config(config, encryption_key)
    results = [RecognizerResult(d.entity_type, d.start, d.end, d.score) for d in detections]
    engine_result = anonymizer.anonymize(text=text, analyzer_results=results, operators=operators)  # type: ignore[arg-type]
    items = [
        AnonymizedItem(
            entity_type=i.entity_type, start=i.start, end=i.end, operator=i.operator, text=i.text
        )
        for i in sorted(engine_result.items, key=lambda i: i.start)
    ]
    return AnonymizeResult(text=engine_result.text, items=items)

"""Analiza i anonimizacja tekstu według profilu."""

from __future__ import annotations

from typing import Any

from presidio_analyzer import AnalyzerEngine, EntityRecognizer, PatternRecognizer, RecognizerResult
from presidio_anonymizer import AnonymizerEngine
from presidio_anonymizer.entities import OperatorConfig as PresidioOperator
from pydantic import BaseModel, Field

from app.profiles.schemas import OperatorConfig, ProfileData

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


def analyze(analyzer: AnalyzerEngine, text: str, profile: ProfileData) -> list[Detection]:
    ad_hoc: list[EntityRecognizer] = []
    entities = list(profile.entities) if profile.entities is not None else None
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
    results = sorted(_drop_contained(results), key=lambda r: (r.start, -r.end))
    return [_to_detection(r, text) for r in results]


def _drop_contained(results: list[RecognizerResult]) -> list[RecognizerResult]:
    """Usuwa wykrycia leżące w całości wewnątrz innego wykrycia o nie mniejszej pewności.

    Presidio zostawia nakładające się wyniki różnych typów, np. fragment numeru rachunku
    rozpoznany też jako karta płatnicza lub data, albo domenę w adresie e-mail jako URL.
    """
    kept = []
    for r in results:
        covered = any(
            o is not r
            and o.start <= r.start
            and r.end <= o.end
            and (o.end - o.start) > (r.end - r.start)
            and o.score >= r.score
            for o in results
        )
        if not covered:
            kept.append(r)
    return kept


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

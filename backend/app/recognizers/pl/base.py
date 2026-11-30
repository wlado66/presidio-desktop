"""Wspólna baza rozpoznawaczy regex: wartość w grupie `v`, suma kontrolna, wynik niepewny.

Różnice względem `PatternRecognizer` z Presidio:
- wzorzec może mieć nazwaną grupę `v`; wykryciem jest wtedy tylko ta grupa (np. sam login
  po słowie „skype:”), a słowo kluczowe zostaje w tekście;
- `checksum()` zwraca True/False/None. Błędna suma kontrolna nie zawsze odrzuca wynik:
  rozpoznawacz z `UNCERTAIN_SCORE` zgłasza wtedy wykrycie niepewne (niższy wynik
  i wyjaśnienie „sprawdź”), np. PESEL z literówką w piśmie.
"""

from __future__ import annotations

import re

from presidio_analyzer import (
    AnalysisExplanation,
    EntityRecognizer,
    Pattern,
    PatternRecognizer,
    RecognizerResult,
)
from presidio_analyzer.nlp_engine import NlpArtifacts

INVALID_CHECKSUM_NOTE = "Niepoprawna suma kontrolna: wykrycie niepewne, sprawdź je w przeglądzie."
DEFAULT_FLAGS = re.DOTALL | re.MULTILINE | re.IGNORECASE


class PlRegexRecognizer(PatternRecognizer):
    """Rozpoznawacz wzorców; podklasy ustawiają ENTITY, PATTERNS, CONTEXT."""

    ENTITY = ""
    PATTERNS: list[Pattern] = []
    CONTEXT: list[str] = []
    # Wynik przy błędnej sumie kontrolnej; None = wynik odrzucony.
    UNCERTAIN_SCORE: float | None = None
    # Wyjaśnienie dołączane do każdego wykrycia (np. dane szczególnej kategorii).
    NOTE: str | None = None
    # Nazwa rozpoznawacza w wyjaśnieniach (domyślnie nazwa klasy).
    NAME: str | None = None

    def __init__(self, supported_language: str = "pl") -> None:
        super().__init__(
            supported_entity=self.ENTITY,
            patterns=self.PATTERNS,
            context=self.CONTEXT,
            supported_language=supported_language,
            name=self.NAME or type(self).__name__,
            global_regex_flags=DEFAULT_FLAGS,
        )
        self._compiled = [(p, re.compile(p.regex, DEFAULT_FLAGS)) for p in self.PATTERNS]

    def checksum(self, value: str) -> bool | None:
        """True: suma poprawna, False: błędna, None: format bez sumy kontrolnej."""
        return None

    def validate_result(self, pattern_text: str) -> bool | None:
        return self.checksum(pattern_text)

    def analyze(
        self,
        text: str,
        entities: list[str],
        nlp_artifacts: NlpArtifacts | None = None,
        regex_flags: int | None = None,
    ) -> list[RecognizerResult]:
        results: list[RecognizerResult] = []
        name = str(self.NAME or type(self).__name__)
        for pattern, regex in self._compiled:
            for match in regex.finditer(text):
                start, end = match.span("v") if "v" in regex.groupindex else match.span()
                if start < 0 or not text[start:end].strip():
                    continue
                valid = self.checksum(text[start:end])
                score, note = pattern.score, self.NOTE
                if valid is True:
                    score = EntityRecognizer.MAX_SCORE
                elif valid is False:
                    if self.UNCERTAIN_SCORE is None:
                        continue
                    score, note = self.UNCERTAIN_SCORE, INVALID_CHECKSUM_NOTE
                explanation = AnalysisExplanation(
                    recognizer=name,
                    original_score=pattern.score,
                    pattern_name=pattern.name,
                    pattern=pattern.regex,
                    validation_result=valid,  # type: ignore[arg-type]  # None = brak sumy
                    textual_explanation=note,  # type: ignore[arg-type]
                )
                explanation.score = score
                results.append(
                    RecognizerResult(
                        entity_type=self.ENTITY,
                        start=start,
                        end=end,
                        score=score,
                        analysis_explanation=explanation,
                        recognition_metadata={
                            RecognizerResult.RECOGNIZER_NAME_KEY: name,
                            RecognizerResult.RECOGNIZER_IDENTIFIER_KEY: self.id,
                        },
                    )
                )
        return results


def words(*stems: str) -> str:
    """Alternatywa rdzeni słów z dowolną końcówką (odmiana), ograniczona do całych słów."""
    return r"(?<!\w)(?:" + "|".join(stems) + r")\w*"

"""Leniwe ładowanie silników Presidio (jeden zestaw na proces roboczy).

Modele NLP są ciężkie, dlatego ładujemy je raz, w tle, a interfejs pokazuje
stan „Uruchamianie silnika…” do czasu zakończenia.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from presidio_analyzer import AnalyzerEngine
    from presidio_anonymizer import AnonymizerEngine

logger = logging.getLogger(__name__)


class ModelNotInstalledError(RuntimeError):
    """Model NLP nie jest zainstalowany, a pobieranie jest zablokowane (tryb offline)."""


class EngineState(StrEnum):
    """Stan silnika widoczny w interfejsie."""

    NOT_STARTED = "not_started"
    LOADING = "loading"
    READY = "ready"
    ERROR = "error"


@dataclass
class EngineStatus:
    """Migawka stanu silnika."""

    state: EngineState
    languages: list[str] = field(default_factory=list)
    error: str | None = None


class PresidioEngines:
    """Kontener na AnalyzerEngine i AnonymizerEngine, bezpieczny wątkowo."""

    def __init__(self, languages: list[str], nlp_config_file: Path | None = None) -> None:
        self._languages = languages
        self._nlp_config_file = nlp_config_file
        self._lock = threading.Lock()
        self._state = EngineState.NOT_STARTED
        self._error: str | None = None
        self._loaded_languages: list[str] = []
        self.analyzer: AnalyzerEngine | None = None
        self.anonymizer: AnonymizerEngine | None = None

    def status(self) -> EngineStatus:
        """Zwraca aktualny stan silnika."""
        with self._lock:
            return EngineStatus(self._state, list(self._loaded_languages), self._error)

    def start_background(self) -> None:
        """Uruchamia ładowanie silnika w wątku tła (wywołanie wielokrotne jest bezpieczne)."""
        with self._lock:
            if self._state in (EngineState.LOADING, EngineState.READY):
                return
            self._state = EngineState.LOADING
            self._error = None
        threading.Thread(target=self._load, name="presidio-loader", daemon=True).start()

    def _load(self) -> None:
        try:
            analyzer, anonymizer, languages = self._build()
        except Exception as exc:  # noqa: BLE001 – błąd pokazujemy w interfejsie
            logger.exception("Nie udało się uruchomić silnika Presidio")
            with self._lock:
                self._state = EngineState.ERROR
                self._error = str(exc)
            return
        with self._lock:
            self.analyzer = analyzer
            self.anonymizer = anonymizer
            self._loaded_languages = languages
            self._state = EngineState.READY
        logger.info("Silnik Presidio gotowy, języki: %s", ", ".join(languages))

    def _build(self) -> tuple[AnalyzerEngine, AnonymizerEngine, list[str]]:
        from presidio_analyzer import AnalyzerEngine
        from presidio_analyzer.nlp_engine import NlpEngineProvider
        from presidio_anonymizer import AnonymizerEngine

        if self._nlp_config_file is not None:
            provider = NlpEngineProvider(conf_file=str(self._nlp_config_file))
        else:
            nlp_configuration = _default_nlp_configuration(self._languages)
            # Presidio samo pobiera brakujące modele spaCy z internetu – w trybie offline
            # sprawdzamy to wcześniej i zgłaszamy czytelny błąd.
            ensure_spacy_models_installed(nlp_configuration)
            provider = NlpEngineProvider(nlp_configuration=nlp_configuration)
        nlp_engine = provider.create_engine()
        analyzer = AnalyzerEngine(nlp_engine=nlp_engine, supported_languages=self._languages)
        if "pl" in self._languages:
            from app.recognizers.pl import polish_recognizers

            for recognizer in polish_recognizers():
                analyzer.registry.add_recognizer(recognizer)
        anonymizer = AnonymizerEngine()  # type: ignore[no-untyped-call]
        return analyzer, anonymizer, list(self._languages)


_SPACY_MODELS = {"pl": "pl_core_news_lg", "en": "en_core_web_lg"}


def _default_nlp_configuration(languages: list[str]) -> dict[str, object]:
    """Domyślna konfiguracja spaCy dla wybranych języków (modele muszą być zainstalowane)."""
    return {
        "nlp_engine_name": "spacy",
        "models": [
            {"lang_code": lang, "model_name": _SPACY_MODELS[lang]}
            for lang in languages
            if lang in _SPACY_MODELS
        ],
        "ner_model_configuration": {
            "model_to_presidio_entity_mapping": NER_ENTITY_MAPPING,
            "low_confidence_score_multiplier": 0.4,
            "low_score_entity_names": ["ORG", "ORGANIZATION", "orgName"],
        },
    }


# Etykiety NER: angielskie modele spaCy (PER, GPE…) oraz polskie (persName, placeName…).
# Domyślna konfiguracja Presidio nie zna polskich etykiet, więc bez tego mapowania
# imiona, nazwiska i miejsca w polskim tekście nie są wykrywane.
NER_ENTITY_MAPPING: dict[str, str] = {
    "PER": "PERSON",
    "PERSON": "PERSON",
    "NORP": "NRP",
    "FAC": "LOCATION",
    "LOC": "LOCATION",
    "GPE": "LOCATION",
    "LOCATION": "LOCATION",
    "ORG": "ORGANIZATION",
    "ORGANIZATION": "ORGANIZATION",
    "DATE": "DATE_TIME",
    "TIME": "DATE_TIME",
    "persName": "PERSON",
    "placeName": "LOCATION",
    "geogName": "LOCATION",
    "orgName": "ORGANIZATION",
    "date": "DATE_TIME",
    "time": "DATE_TIME",
}


def ensure_spacy_models_installed(nlp_configuration: dict[str, object]) -> None:
    """Rzuca ModelNotInstalledError, jeśli któregoś modelu spaCy brak lokalnie."""
    import spacy.util

    models = nlp_configuration.get("models", [])
    assert isinstance(models, list)
    missing = [m["model_name"] for m in models if not spacy.util.is_package(m["model_name"])]
    if missing:
        raise ModelNotInstalledError(
            "Brak zainstalowanych modeli językowych: "
            + ", ".join(missing)
            + ". Zainstaluj je z pakietu instalacyjnego (aplikacja nie pobiera danych z internetu)."
        )

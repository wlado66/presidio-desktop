import pytest
import spacy
from presidio_analyzer import AnalyzerEngine
from presidio_analyzer.nlp_engine import SpacyNlpEngine
from spacy.language import Language
from spacy.tokens import Doc

from app.core.offline import enforce_offline
from app.recognizers.pl import polish_recognizers

enforce_offline()


@Language.component("test_lower_lemma")
def _lower_lemma(doc: Doc) -> Doc:
    for token in doc:
        token.lemma_ = token.lower_
    return doc


class BlankSpacyNlpEngine(SpacyNlpEngine):
    """Silnik NLP na pustych modelach spaCy: tokenizacja i proste lematy, bez NER.

    Pozwala testować rozpoznawacze regex/sumy kontrolne razem ze słowami kontekstowymi,
    bez pobierania dużych modeli.
    """

    def __init__(self) -> None:
        super().__init__(
            models=[{"lang_code": "pl", "model_name": "-"}, {"lang_code": "en", "model_name": "-"}]
        )

    def load(self) -> None:
        self.nlp = {}
        for lang in ("pl", "en"):
            nlp = spacy.blank(lang)
            nlp.add_pipe("test_lower_lemma")
            self.nlp[lang] = nlp


def build_test_analyzer() -> AnalyzerEngine:
    nlp_engine = BlankSpacyNlpEngine()
    nlp_engine.load()
    analyzer = AnalyzerEngine(nlp_engine=nlp_engine, supported_languages=["pl", "en"])
    for recognizer in polish_recognizers():
        analyzer.registry.add_recognizer(recognizer)
    return analyzer


@pytest.fixture(scope="session")
def analyzer() -> AnalyzerEngine:
    return build_test_analyzer()


@pytest.fixture
def ready_client(tmp_path, analyzer):  # type: ignore[no-untyped-def]
    """Klient API z gotowym silnikiem testowym i świeżą bazą."""
    import time

    from fastapi.testclient import TestClient
    from presidio_anonymizer import AnonymizerEngine

    from app.core.config import Settings
    from app.engines.presidio_engine import EngineState
    from app.main import create_app

    app = create_app(
        Settings(preload_engine=False, frontend_dist=tmp_path / "x", data_dir=tmp_path)
    )
    engines = app.state.engines
    engines._build = lambda: (analyzer, AnonymizerEngine(), ["pl", "en"])
    with TestClient(app) as client:
        engines.start_background()
        while engines.status().state == EngineState.LOADING:
            time.sleep(0.01)
        yield client

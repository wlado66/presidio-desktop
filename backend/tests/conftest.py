import os
import socket

import pytest
import spacy
from presidio_analyzer import AnalyzerEngine
from presidio_analyzer.nlp_engine import SpacyNlpEngine
from spacy.language import Language
from spacy.tokens import Doc

from app.core.offline import enforce_offline
from app.recognizers.pl import register_polish

enforce_offline()
# Testy nigdy nie pytają GitHuba o aktualizacje (testy aktualizacji podają atrapę sieci).
os.environ["ANONIMIZATOR_UPDATE_CHECK"] = "false"

LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1", "testserver"}


class NetworkBlockedError(OSError):
    """Test próbował połączyć się z internetem."""


@pytest.fixture(autouse=True)
def block_network(monkeypatch):  # type: ignore[no-untyped-def]
    """Praca offline: każde połączenie poza ten komputer kończy się błędem."""
    real_connect = socket.socket.connect
    real_getaddrinfo = socket.getaddrinfo

    def _host(address: object) -> str:
        return str(address[0] if isinstance(address, tuple) else address)

    def guarded_connect(self, address):  # type: ignore[no-untyped-def]
        if self.family in (socket.AF_INET, socket.AF_INET6) and _host(address) not in LOCAL_HOSTS:
            raise NetworkBlockedError(f"Połączenie sieciowe zablokowane w testach: {address}")
        return real_connect(self, address)

    def guarded_getaddrinfo(host, *args, **kwargs):  # type: ignore[no-untyped-def]
        if host is not None and str(host) not in LOCAL_HOSTS:
            raise NetworkBlockedError(f"DNS zablokowany w testach: {host}")
        return real_getaddrinfo(host, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    monkeypatch.setattr(socket, "getaddrinfo", guarded_getaddrinfo)


@pytest.fixture(autouse=True)
def reset_recognizer_settings():  # type: ignore[no-untyped-def]
    """Ustawienia ekranu Rozpoznawacze są globalne w procesie: każdy test zaczyna od zera."""
    from app.recognizers import custom

    custom.set_current(custom.RecognizerConfig())
    yield
    custom.set_current(custom.RecognizerConfig())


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
    register_polish(analyzer)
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

import time

import pytest

from app.engines.presidio_engine import EngineState, PresidioEngines


def _wait(engines: PresidioEngines, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while engines.status().state == EngineState.LOADING and time.monotonic() < deadline:
        time.sleep(0.01)


def test_engine_reports_ready(monkeypatch: pytest.MonkeyPatch) -> None:
    engines = PresidioEngines(["pl"])
    monkeypatch.setattr(engines, "_build", lambda: (object(), object(), ["pl"]))
    engines.start_background()
    _wait(engines)
    status = engines.status()
    assert status.state == EngineState.READY
    assert status.languages == ["pl"]


def test_engine_reports_error(monkeypatch: pytest.MonkeyPatch) -> None:
    engines = PresidioEngines(["pl"])

    def boom() -> None:
        raise OSError("Brak modelu pl_core_news_lg")

    monkeypatch.setattr(engines, "_build", boom)
    engines.start_background()
    _wait(engines)
    status = engines.status()
    assert status.state == EngineState.ERROR
    assert status.error is not None and "pl_core_news_lg" in status.error


def test_missing_spacy_model_is_reported_not_downloaded(monkeypatch: pytest.MonkeyPatch) -> None:
    import spacy.util

    from app.engines.presidio_engine import ModelNotInstalledError, ensure_spacy_models_installed

    monkeypatch.setattr(spacy.util, "is_package", lambda name: name == "en_core_web_lg")
    conf = {"models": [{"lang_code": "pl", "model_name": "pl_core_news_lg"}]}
    with pytest.raises(ModelNotInstalledError, match="pl_core_news_lg"):
        ensure_spacy_models_installed(conf)


def test_installed_models_pass(monkeypatch: pytest.MonkeyPatch) -> None:
    import spacy.util

    from app.engines.presidio_engine import ensure_spacy_models_installed

    monkeypatch.setattr(spacy.util, "is_package", lambda name: True)
    ensure_spacy_models_installed(
        {"models": [{"lang_code": "pl", "model_name": "pl_core_news_lg"}]}
    )


def test_polish_ner_labels_are_mapped() -> None:
    from app.engines.presidio_engine import NER_ENTITY_MAPPING

    assert NER_ENTITY_MAPPING["persName"] == "PERSON"
    assert NER_ENTITY_MAPPING["placeName"] == "LOCATION"

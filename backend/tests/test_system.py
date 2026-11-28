from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.engines.presidio_engine import EngineState, _default_nlp_configuration
from app.main import create_app


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    settings = Settings(preload_engine=False, frontend_dist=tmp_path / "missing", data_dir=tmp_path)
    return TestClient(create_app(settings))


def test_health(client: TestClient) -> None:
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["mode"] == "station"


def test_engine_not_started_without_preload(client: TestClient) -> None:
    resp = client.get("/api/engine/status")
    assert resp.status_code == 200
    assert resp.json()["state"] == EngineState.NOT_STARTED


def test_offline_env_is_enforced(client: TestClient) -> None:
    import os

    assert os.environ["HF_HUB_OFFLINE"] == "1"
    assert os.environ["TRANSFORMERS_OFFLINE"] == "1"


def test_default_nlp_configuration_polish_first() -> None:
    conf = _default_nlp_configuration(["pl", "en"])
    models = conf["models"]
    assert isinstance(models, list)
    assert models[0] == {"lang_code": "pl", "model_name": "pl_core_news_lg"}


def test_frontend_served_when_built(tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html>Anonimizator</html>", encoding="utf-8")
    client = TestClient(
        create_app(Settings(preload_engine=False, frontend_dist=dist, data_dir=tmp_path))
    )
    assert "Anonimizator" in client.get("/").text
    assert client.get("/api/health").status_code == 200


def test_tldextract_does_not_download(client: TestClient) -> None:
    import tldextract.tldextract as tld

    assert tld.TLD_EXTRACTOR.suffix_list_urls == ()

from fastapi.testclient import TestClient

TEXT = "Klient: PESEL 44051401359, e-mail jan.kowalski@example.com, NIP 123-456-32-18."


def _analyze(client: TestClient, **profile: object) -> list[dict[str, object]]:
    resp = client.post(
        "/api/text/analyze", json={"text": TEXT, "profile": {"name": "t", **profile}}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["detections"]


def test_analyze_returns_detections_with_explanation(ready_client: TestClient) -> None:
    detections = _analyze(ready_client)
    types = {d["entity_type"] for d in detections}
    assert {"PL_PESEL", "EMAIL_ADDRESS", "PL_NIP"} <= types
    pesel = next(d for d in detections if d["entity_type"] == "PL_PESEL")
    assert pesel["text"] == "44051401359"
    assert pesel["explanation"]["recognizer"] == "PlPeselRecognizer"


def test_analyze_by_builtin_profile_id(ready_client: TestClient) -> None:
    pid = ready_client.get("/api/profiles").json()[0]["id"]
    resp = ready_client.post("/api/text/analyze", json={"text": TEXT, "profile_id": pid})
    assert resp.status_code == 200
    assert resp.json()["detections"]


def test_entity_filter_allow_and_deny_list(ready_client: TestClient) -> None:
    only_pesel = _analyze(ready_client, entities=["PL_PESEL"])
    assert {d["entity_type"] for d in only_pesel} == {"PL_PESEL"}

    allowed = _analyze(ready_client, allow_list=["jan.kowalski@example.com"])
    assert "EMAIL_ADDRESS" not in {d["entity_type"] for d in allowed}

    denied = _analyze(ready_client, deny_list=["Klient"])
    assert any(d["entity_type"] == "DENY_LIST" and d["text"] == "Klient" for d in denied)


def test_anonymize_per_entity_operators(ready_client: TestClient) -> None:
    profile = {
        "name": "t",
        "operators": {
            "PL_PESEL": {
                "type": "mask",
                "params": {"masking_char": "*", "chars_to_mask": 7, "from_end": False},
            },
            "EMAIL_ADDRESS": {"type": "redact"},
        },
    }
    detections = ready_client.post(
        "/api/text/analyze", json={"text": TEXT, "profile": profile}
    ).json()["detections"]
    resp = ready_client.post(
        "/api/text/anonymize", json={"text": TEXT, "profile": profile, "detections": detections}
    )
    assert resp.status_code == 200
    out = resp.json()["text"]
    assert "*******1359" in out
    assert "jan.kowalski" not in out
    assert "<PL_NIP>" in out


def test_manual_detection_is_anonymized(ready_client: TestClient) -> None:
    manual = [{"entity_type": "PERSON", "start": 0, "end": 6, "manual": True}]
    resp = ready_client.post(
        "/api/text/anonymize", json={"text": TEXT, "profile": {"name": "t"}, "detections": manual}
    )
    assert resp.json()["text"].startswith("<PERSON>:")


def test_encrypt_requires_key(ready_client: TestClient) -> None:
    profile = {"name": "t", "default_operator": {"type": "encrypt"}}
    det = [{"entity_type": "PL_PESEL", "start": 14, "end": 25}]
    no_key = ready_client.post(
        "/api/text/anonymize", json={"text": TEXT, "profile": profile, "detections": det}
    )
    assert no_key.status_code == 422
    ok = ready_client.post(
        "/api/text/anonymize",
        json={
            "text": TEXT,
            "profile": profile,
            "detections": det,
            "encryption_key": "1234567890123456",
        },
    )
    assert ok.status_code == 200
    assert "44051401359" not in ok.json()["text"]


def test_out_of_range_detection_rejected(ready_client: TestClient) -> None:
    det = [{"entity_type": "X", "start": 0, "end": 10_000}]
    resp = ready_client.post(
        "/api/text/anonymize", json={"text": TEXT, "profile": {"name": "t"}, "detections": det}
    )
    assert resp.status_code == 422


def test_entities_list(ready_client: TestClient) -> None:
    entities = ready_client.get("/api/entities?language=pl").json()
    assert "PL_NIP" in entities and "PL_PESEL" in entities


def test_engine_not_ready_returns_503(tmp_path) -> None:  # type: ignore[no-untyped-def]
    from app.core.config import Settings
    from app.main import create_app

    app = create_app(
        Settings(preload_engine=False, frontend_dist=tmp_path / "x", data_dir=tmp_path)
    )
    with TestClient(app) as client:
        resp = client.post("/api/text/analyze", json={"text": "x", "profile": {"name": "t"}})
        assert resp.status_code == 503


def test_contained_lower_detections_dropped(ready_client: TestClient) -> None:
    text = "Przelew na rachunek 61 1090 1014 0000 0712 1981 2874, mail jan@example.com"
    resp = ready_client.post("/api/text/analyze", json={"text": text, "profile": {"name": "t"}})
    types = [d["entity_type"] for d in resp.json()["detections"]]
    assert "PL_NRB" in types and "EMAIL_ADDRESS" in types
    assert "CREDIT_CARD" not in types
    assert "URL" not in types


def test_default_profile_is_full_anonymization(ready_client: TestClient) -> None:
    assert ready_client.get("/api/profiles").json()[0]["name"] == "Pełna anonimizacja"

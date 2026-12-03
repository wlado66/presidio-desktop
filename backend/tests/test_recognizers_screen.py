"""Ekran Rozpoznawacze: wbudowane (włącz/wyłącz), własne rozpoznawacze, test na żywo."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

PESEL = "44051401359"
CASE = "SO.1234.5.2026"
CASE_REGEX = r"\bSO\.\d{4}\.\d+\.\d{4}\b"


def _custom(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "name": "Sygnatura sprawy",
        "entity_type": "nr_sprawy",
        "language": "pl",
        "patterns": [{"name": "znak sprawy", "regex": CASE_REGEX, "score": 0.4}],
        "context": ["sprawa", "znak"],
    }
    return body | overrides


def _types(client: TestClient, text: str, **profile: Any) -> list[str]:
    body = {"text": text, "profile": {"name": "test", **profile}}
    resp = client.post("/api/text/analyze", json=body)
    assert resp.status_code == 200, resp.text
    return [d["entity_type"] for d in resp.json()["detections"]]


def test_builtin_list_and_disable(ready_client: TestClient) -> None:
    data = ready_client.get("/api/recognizers").json()
    builtin = {b["name"]: b for b in data["builtin"]}
    assert data["custom"] == []
    pesel = builtin["PlPeselRecognizer"]
    assert pesel["entities"] == ["PL_PESEL"] and pesel["languages"] == ["pl"]
    assert pesel["kind"] == "pattern" and pesel["enabled"] is True
    assert builtin["SpacyRecognizer"]["kind"] == "ner"
    assert builtin["PhoneRecognizer"]["kind"] == "other"  # „ner” w nazwie to nie model NER
    assert builtin["EmailRecognizer"]["languages"] == ["en", "pl"]

    text = f"PESEL {PESEL}"
    assert "PL_PESEL" in _types(ready_client, text)
    off = ready_client.put("/api/recognizers/builtin/PlPeselRecognizer", json={"enabled": False})
    assert off.status_code == 200 and off.json()["enabled"] is False
    assert "PL_PESEL" not in _types(ready_client, text)
    listed = {b["name"]: b for b in ready_client.get("/api/recognizers").json()["builtin"]}
    assert listed["PlPeselRecognizer"]["enabled"] is False
    ready_client.put("/api/recognizers/builtin/PlPeselRecognizer", json={"enabled": True})
    assert "PL_PESEL" in _types(ready_client, text)

    missing = ready_client.put("/api/recognizers/builtin/Nieznany", json={"enabled": False})
    assert missing.status_code == 404
    ops = [e["operation"] for e in ready_client.get("/api/audit").json()["entries"]]
    assert "recognizer_disable" in ops and "recognizer_enable" in ops


def test_custom_recognizer_lifecycle(ready_client: TestClient) -> None:
    created = ready_client.post("/api/recognizers/custom", json=_custom())
    assert created.status_code == 201, created.text
    rec = created.json()
    assert rec["entity_type"] == "NR_SPRAWY" and rec["enabled"] is True

    text = f"Dotyczy sprawy znak {CASE} z dnia wczoraj."
    assert "NR_SPRAWY" in _types(ready_client, text)
    # nowy typ działa także w profilu z wybraną listą typów; jest na liście typów
    assert "NR_SPRAWY" in _types(ready_client, text, entities=["PERSON"])
    assert "NR_SPRAWY" in ready_client.get("/api/entities?language=pl").json()
    assert "NR_SPRAWY" not in _types(ready_client, text, language="en")

    off = ready_client.put(f"/api/recognizers/custom/{rec['id']}", json=_custom(enabled=False))
    assert off.status_code == 200 and off.json()["enabled"] is False
    assert "NR_SPRAWY" not in _types(ready_client, text)
    assert "NR_SPRAWY" not in ready_client.get("/api/entities?language=pl").json()

    assert ready_client.delete(f"/api/recognizers/custom/{rec['id']}").status_code == 204
    assert ready_client.get("/api/recognizers").json()["custom"] == []
    assert ready_client.delete(f"/api/recognizers/custom/{rec['id']}").status_code == 404


def test_custom_for_builtin_type_respects_profile(ready_client: TestClient) -> None:
    """Dodatkowy wzorzec dla typu wbudowanego działa tylko, gdy profil ten typ wykrywa."""
    body = _custom(
        name="PESEL z kreskami",
        entity_type="PL_PESEL",
        patterns=[{"name": "kreski", "regex": r"\b\d{6}-\d{5}\b", "score": 0.9}],
    )
    assert ready_client.post("/api/recognizers/custom", json=body).status_code == 201
    text = "Numer 440514-01359."
    assert "PL_PESEL" in _types(ready_client, text)
    assert "PL_PESEL" not in _types(ready_client, text, entities=["PERSON"])


def test_validation_errors(ready_client: TestClient) -> None:
    post = lambda body: ready_client.post("/api/recognizers/custom", json=body)  # noqa: E731
    bad_regex = post(_custom(patterns=[{"name": "x", "regex": "(abc", "score": 0.5}]))
    assert bad_regex.status_code == 422 and "wyrażenie regularne" in bad_regex.text
    assert post(_custom(patterns=[{"name": "x", "regex": "a*", "score": 0.5}])).status_code == 422
    assert post(_custom(entity_type="nr sprawy!")).status_code == 422
    assert post(_custom(patterns=[], deny_list=[])).status_code == 422
    assert post(_custom(name="  ")).status_code == 422
    assert post(_custom(name="PlPeselRecognizer")).status_code == 409
    assert post(_custom()).status_code == 201
    assert post(_custom()).status_code == 409


def test_live_test_context_and_case(ready_client: TestClient) -> None:
    def test(text: str, **overrides: Any) -> list[dict[str, Any]]:
        resp = ready_client.post(
            "/api/recognizers/test", json={"recognizer": _custom(**overrides), "text": text}
        )
        assert resp.status_code == 200, resp.text
        return resp.json()["detections"]  # type: ignore[no-any-return]

    plain = test(f"Numer {CASE}.")
    boosted = test(f"Znak sprawy {CASE}.")
    assert [d["text"] for d in plain] == [CASE] and [d["text"] for d in boosted] == [CASE]
    assert boosted[0]["score"] > plain[0]["score"]
    assert boosted[0]["explanation"]["recognizer"] == "Sygnatura sprawy"
    assert boosted[0]["explanation"]["supportive_context_word"]
    # nic nie zapisano
    assert ready_client.get("/api/recognizers").json()["custom"] == []

    words = {"patterns": [], "deny_list": ["ABC Serwis"], "entity_type": "FIRMA"}
    assert [d["text"] for d in test("abc serwis i ABC Serwis", **words)] == [
        "abc serwis",
        "ABC Serwis",
    ]
    assert [d["text"] for d in test("abc serwis i ABC Serwis", case_sensitive=True, **words)] == [
        "ABC Serwis"
    ]
    upper = test("so.1234.5.2026 i SO.1234.5.2026", case_sensitive=True)
    assert [d["text"] for d in upper] == [CASE]

"""ReDoS: wzorce z katastrofalnym nawrotem są odrzucane przy zapisie rozpoznawacza, w teście
na żywo (dostępnym dla każdego użytkownika) i na liście dozwolonej profilu w trybie „regex”."""

import time

import pytest
from fastapi.testclient import TestClient
from presidio_analyzer import AnalyzerEngine, PatternRecognizer

from app.core.regex_safety import UnsafeRegexError, ensure_safe_regex

EVIL = [r"(a+)+$", r"(\w+\s?)*$", r"(a|aa)+$", r"(x+x+)+y"]
GOOD = [
    r"\b\d{3}-\d{3}-\d{2}-\d{2}\b",
    r"\b[A-Z]{2,3}\.\d{4}\.\d+\.\d{4}\b",
    r"\bJan\b",
    r"(?:ul\.|ulica)\s+\w+(?:\s+\w+){0,3}\s+\d+[a-z]?",
    r"[\w.+-]+@[\w-]+\.[\w.]+",
]


@pytest.mark.parametrize("pattern", EVIL)
def test_catastrophic_patterns_are_rejected_quickly(pattern: str) -> None:
    started = time.monotonic()
    with pytest.raises(UnsafeRegexError, match="ReDoS"):
        ensure_safe_regex(pattern)
    assert time.monotonic() - started < 5


@pytest.mark.parametrize("pattern", GOOD)
def test_typical_patterns_are_accepted(pattern: str) -> None:
    ensure_safe_regex(pattern)


def test_own_polish_recognizers_pass_the_check(analyzer: AnalyzerEngine) -> None:
    """Brak fałszywych alarmów na wzorcach aplikacji (polskie rozpoznawacze)."""
    own = [
        (r.name, p.regex)
        for r in analyzer.registry.recognizers
        if isinstance(r, PatternRecognizer) and type(r).__module__.startswith("app.")
        for p in r.patterns
    ]
    assert len(own) > 10
    for name, pattern in own:
        try:
            ensure_safe_regex(pattern)
        except UnsafeRegexError:
            pytest.fail(f"{name}: {pattern}")


def _recognizer(regex: str, case_sensitive: bool = False) -> dict:  # type: ignore[type-arg]
    return {
        "name": "Znak sprawy",
        "entity_type": "NR_SPRAWY",
        "case_sensitive": case_sensitive,
        "patterns": [{"name": "znak", "regex": regex, "score": 0.6}],
    }


@pytest.mark.parametrize("case_sensitive", [False, True])
def test_custom_recognizer_with_redos_pattern_is_refused(
    ready_client: TestClient, case_sensitive: bool
) -> None:
    resp = ready_client.post("/api/recognizers/custom", json=_recognizer(r"(a+)+$", case_sensitive))
    assert resp.status_code == 422
    assert "ReDoS" in resp.json()["detail"]
    assert ready_client.get("/api/recognizers").json()["custom"] == []

    ok = ready_client.post("/api/recognizers/custom", json=_recognizer(r"\bSO\.\d{4}\b")).json()
    resp = ready_client.put(f"/api/recognizers/custom/{ok['id']}", json=_recognizer(r"(\w+\s?)*$"))
    assert resp.status_code == 422


def test_live_test_refuses_redos_before_running(ready_client: TestClient) -> None:
    """Test na żywo jest dostępny dla każdego użytkownika serwera: bez kontroli jeden wzorzec
    zablokowałby wątek analizy na długo."""
    started = time.monotonic()
    resp = ready_client.post(
        "/api/recognizers/test",
        json={"recognizer": _recognizer(r"(a+)+$"), "text": "a" * 5000 + "!"},
    )
    assert resp.status_code == 422
    assert time.monotonic() - started < 10


def _profile(allow: list[str], match: str = "regex", name: str = "Regex") -> dict:  # type: ignore[type-arg]
    return {"name": name, "allow_list": allow, "allow_list_match": match}


def test_profile_allow_list_regex_is_checked(ready_client: TestClient) -> None:
    resp = ready_client.post("/api/profiles", json=_profile([r"Urząd\s+\w+", r"(a+)+$"]))
    assert resp.status_code == 422 and "ReDoS" in resp.json()["detail"]
    resp = ready_client.post("/api/profiles", json=_profile(["Jan (Kowalski"]))
    assert resp.status_code == 422 and "wyrażeniem regularnym" in resp.json()["detail"]
    # W trybie „exact” wpisy to zwykłe frazy: nawiasy i plusy są dozwolone.
    assert (
        ready_client.post("/api/profiles", json=_profile(["(a+)+$"], "exact", "Frazy")).status_code
        == 201
    )

    created = ready_client.post("/api/profiles", json=_profile([r"Urząd\s+\w+"]))
    assert created.status_code == 201
    pid = created.json()["id"]
    resp = ready_client.put(f"/api/profiles/{pid}", json=_profile([r"(x+x+)+y"]))
    assert resp.status_code == 422
    resp = ready_client.post(
        f"/api/profiles/{pid}/phrases", json={"list": "allow", "phrase": "(a|aa)+$"}
    )
    assert resp.status_code == 422


def test_profile_yaml_import_checks_regex_and_aliases(ready_client: TestClient) -> None:
    evil = "name: Zły\nallow_list_match: regex\nallow_list:\n  - '(a+)+$'\n"
    resp = ready_client.post(
        "/api/profiles/import", content=evil, headers={"Content-Type": "text/plain"}
    )
    assert resp.status_code == 422

    # „Billion laughs” w YAML: aliasy odrzucane od razu, bez rozwijania.
    lol = "a: &a ['x','x','x','x','x','x','x','x','x']\n" + "".join(
        f"{chr(98 + i)}: &{chr(98 + i)} [{','.join(['*' + chr(97 + i)] * 9)}]\n" for i in range(8)
    )
    started = time.monotonic()
    resp = ready_client.post(
        "/api/profiles/import", content=f"name: LOL\n{lol}", headers={"Content-Type": "text/plain"}
    )
    assert resp.status_code == 422 and "aliasy" in resp.json()["detail"]
    assert time.monotonic() - started < 5

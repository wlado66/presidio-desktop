"""Rozpoznawacze na pliku z przykładami (tests/data/przyklady_rozpoznawaczy.txt).

Dla każdego przypadku z listy zgłoszonych braków: fragment ma być wykryty w całości
i z właściwym typem. Fałszywe trafienia (skróty, fragmenty numerów) testujemy na
silniku z „udawanym” NER, bo testy nie ładują modeli spaCy.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from presidio_analyzer import AnalyzerEngine, Pattern, PatternRecognizer

from app.profiles.schemas import ProfileData
from app.recognizers.pl import SPECIAL_CATEGORY_ENTITIES, checksums
from app.text import service
from app.text.service import Detection

SAMPLE = Path(__file__).parent / "data" / "przyklady_rozpoznawaczy.txt"
PROFILE = ProfileData(name="test")


@pytest.fixture(scope="module")
def detections(analyzer: AnalyzerEngine) -> tuple[str, list[Detection]]:
    text = SAMPLE.read_text(encoding="utf-8")
    return text, service.analyze(analyzer, text, PROFILE)


def _locate(text: str, fragment: str) -> int:
    """Pozycja fragmentu; „CVV: |123” = szukaj „CVV: 123”, fragment po znaku |."""
    anchor, _, value = fragment.rpartition("|")
    return text.index(anchor + value) + len(anchor)


def _value(fragment: str) -> str:
    return fragment.rpartition("|")[2]


def _found(text: str, found: list[Detection], fragment: str) -> list[Detection]:
    start = _locate(text, fragment)
    return [d for d in found if d.start == start and d.end == start + len(_value(fragment))]


CASES = [
    ("PL_PASSPORT", "EE 4512908"),
    ("PL_ID_CARD", "CZA 984512"),
    ("PL_PESEL", "85010112346"),
    ("PL_PESEL", "44051401359"),
    ("MESSENGER_ID", "live:.cid.8a3f1e2b9c4d"),
    ("MESSENGER_ID", "jan.kowalski_77"),
    ("MESSENGER_ID", "@jkowalski_test"),
    ("CREDIT_CARD", "4532 8910 4421 9018"),
    ("CARD_EXPIRY", "ważna do |09/27"),
    ("CARD_CVV", "CVV: |123"),
    ("PL_MEDICAL_LICENSE", "PWZ |1234567"),
    ("PL_OTHER_ID", "ZZ-8812"),
    ("MEDICAL_RECORD", "2024/01234"),
    ("BIOMETRIC_ID", "BIO-PL-99412"),
    ("DEVICE_ID", "SN-4X7Q9-2231"),
    ("SESSION_ID", "8f3a9c1d2e4b5a6f7c8d9e0f"),
    ("ONLINE_ID", "GA1.2.1234567890.1700000000"),
    (
        "SSH_KEY",
        "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIGq3j5d8kLmN0pQr7sT9uVwXyZ1a2b3c4d5e6f7g8h9"
        " jan@laptop",
    ),
    ("SSH_KEY", "SHA256:nThbg6kXUpJWGl7E1IGOCspRomTxdCARLviKw6E5SY8"),
    ("GPS_COORDINATES", "52.229676, 21.012229"),
    ("GPS_COORDINATES", "52°13'47\"N 21°00'42\"E"),
    ("USER_LOGIN", "CORP\\k.kowalska-nowak"),
    ("DOCUMENT_NUMBER", "DE-BE-2019-4412"),
    ("HEALTH_DATA", "J45.0"),
    ("HEALTH_DATA", "astma"),
    ("HEALTH_DATA", "cukrzycę"),
    ("HEALTH_DATA", "Metformin 500 mg"),
    ("HEALTH_DATA", "A Rh+"),
    ("HEALTH_DATA", "182 cm"),
    ("HEALTH_DATA", "85 kg"),
    ("RELIGION", "rzymskokatolickie"),
    ("TRADE_UNION", "członkiem NSZZ „Solidarność”"),
    ("POLITICAL_OPINION", "członkiem partii\nNowa Lewica"),
    ("SEXUAL_ORIENTATION", "homoseksualna"),
]


@pytest.mark.parametrize(
    ("entity", "fragment"), CASES, ids=[f"{e}:{_value(f)[:20]}" for e, f in CASES]
)
def test_sample_detected_whole(
    detections: tuple[str, list[Detection]], entity: str, fragment: str
) -> None:
    text, found = detections
    assert entity in {d.entity_type for d in _found(text, found, fragment)}, (
        f"{fragment!r} nie wykryto w całości jako {entity}; wykrycia w pobliżu: "
        + str([(d.entity_type, d.text) for d in found if abs(d.start - text.index(fragment)) < 30])
    )


def test_no_partial_detections_inside_identifiers(
    detections: tuple[str, list[Detection]],
) -> None:
    """Żadne wykrycie nie zaczyna się ani nie kończy w środku numeru z listy przypadków."""
    text, found = detections
    for _, fragment in CASES:
        start = _locate(text, fragment)
        end = start + len(_value(fragment))
        inner = [
            d
            for d in found
            if start <= d.start and d.end <= end and (d.start, d.end) != (start, end)
        ]
        assert not inner, f"{fragment!r}: fragmenty {[(d.entity_type, d.text) for d in inner]}"


# --- błędne sumy kontrolne: wykrycie niepewne ---------------------------------------------
@pytest.mark.parametrize(
    ("entity", "invalid", "valid", "label"),
    [
        ("PL_PESEL", "85010112346", "44051401359", "PESEL"),
        ("PL_PASSPORT", "EE 4512908", None, "Paszport"),
        ("PL_ID_CARD", "CZA 984512", "ABA 300000", "Dowód osobisty"),
        ("CREDIT_CARD", "4532 8910 4421 9018", "4532 0151 1283 0366", "Karta płatnicza"),
    ],
)
def test_invalid_checksum_is_uncertain(
    analyzer: AnalyzerEngine, entity: str, invalid: str, valid: str | None, label: str
) -> None:
    def score(value: str, with_context: bool) -> float:
        text = f"{label}: {value}" if with_context else f"Wartość {value} w tabeli"
        found = [
            d
            for d in service.analyze(
                analyzer, text, PROFILE.model_copy(update={"score_threshold": 0.0})
            )
            if d.entity_type == entity
        ]
        return max((d.score for d in found), default=0.0)

    uncertain = score(invalid, True)
    assert PROFILE.score_threshold <= uncertain < 1.0  # widoczne, ale z niższym wynikiem
    assert score(invalid, False) < PROFILE.score_threshold  # bez kontekstu: pod progiem
    if valid:
        assert score(valid, True) > uncertain
    text = f"{label}: {invalid}"
    d = next(d for d in service.analyze(analyzer, text, PROFILE) if d.entity_type == entity)
    assert d.explanation and "suma kontrolna" in (d.explanation.textual_explanation or "")


def test_luhn_and_pesel_checksums() -> None:
    assert checksums.luhn_valid("4532 0151 1283 0366")
    assert not checksums.luhn_valid("4532 8910 4421 9018")
    assert checksums.pesel_valid("44051401359")
    assert not checksums.pesel_valid("44051401358")


def test_pwz_checksum() -> None:
    base = "234567"
    check = sum(int(d) * (i + 1) for i, d in enumerate(base)) % 11
    assert checksums.pwz_valid(f"{check}{base}")
    assert not checksums.pwz_valid(f"{(check + 1) % 10}{base}")
    assert not checksums.pwz_valid("0000000")


def test_pwz_valid_scores_higher(analyzer: AnalyzerEngine) -> None:
    base = "234567"
    valid = f"{sum(int(d) * (i + 1) for i, d in enumerate(base)) % 11}{base}"

    def score(number: str) -> float:
        found = service.analyze(analyzer, f"Lekarz, PWZ {number}", PROFILE)
        return max((d.score for d in found if d.entity_type == "PL_MEDICAL_LICENSE"), default=0)

    assert score(valid) > score("1234567") >= PROFILE.score_threshold


# --- kontekst podnosi wynik -----------------------------------------------------------------
@pytest.mark.parametrize(
    ("entity", "with_context", "without_context"),
    [
        ("GPS_COORDINATES", "Współrzędne GPS: 52.229676, 21.012229", "Wynik 52.229676, 21.012229"),
        ("HEALTH_DATA", "Rozpoznanie ICD J45", "Formularz J45"),
        ("POLITICAL_OPINION", "Jest członkiem i sympatykiem: Lewica", "Lewica"),
    ],
)
def test_context_raises_score(
    analyzer: AnalyzerEngine, entity: str, with_context: str, without_context: str
) -> None:
    low = PROFILE.model_copy(update={"score_threshold": 0.0})

    def score(text: str) -> float:
        found = service.analyze(analyzer, text, low)
        return max((d.score for d in found if d.entity_type == entity), default=0.0)

    assert score(with_context) > score(without_context)


# --- dane szczególnej kategorii jako grupa w profilu ----------------------------------------
def test_special_categories_group_in_profile(analyzer: AnalyzerEngine) -> None:
    text = "Rozpoznanie: astma. Wyznanie: prawosławne. PESEL 44051401359."
    on = {d.entity_type for d in service.analyze(analyzer, text, PROFILE)}
    assert {"HEALTH_DATA", "RELIGION", "PL_PESEL"} <= on

    off = PROFILE.model_copy(update={"special_categories": False})
    found = {d.entity_type for d in service.analyze(analyzer, text, off)}
    assert "PL_PESEL" in found and not found & set(SPECIAL_CATEGORY_ENTITIES)

    # Profil z listą typów zapisany przed dodaniem grupy: grupa domyślnie włączona.
    listed = ProfileData(name="stary", entities=["PL_PESEL"])
    found = {d.entity_type for d in service.analyze(analyzer, text, listed)}
    assert found == {"PL_PESEL", "HEALTH_DATA", "RELIGION"}


def test_special_category_detection_has_review_note(analyzer: AnalyzerEngine) -> None:
    d = next(
        d
        for d in service.analyze(analyzer, "Pacjent choruje na cukrzycę.", PROFILE)
        if d.entity_type == "HEALTH_DATA"
    )
    assert d.explanation and "art. 9 RODO" in (d.explanation.textual_explanation or "")


@pytest.mark.parametrize(
    "text",
    [
        "Wniosek ciąży na urzędzie od dawna.",
        "Jaskrawy kolor ścian.",
        "Gejzer w parku narodowym.",
        "Pracujemy razem z sąsiadami.",
        "Solidarność społeczna jest ważna.",
        "Sprawa ZK.0012 w toku.",
    ],
)
def test_special_categories_no_false_positives(analyzer: AnalyzerEngine, text: str) -> None:
    found = {d.entity_type for d in service.analyze(analyzer, text, PROFILE)}
    assert not found & set(SPECIAL_CATEGORY_ENTITIES), found


# --- fałszywe trafienia ---------------------------------------------------------------------
@pytest.fixture
def noisy_analyzer() -> AnalyzerEngine:
    """Silnik testowy + rozpoznawacze naśladujące błędy modelu NER, daty i telefonu."""
    from conftest import build_test_analyzer

    engine = build_test_analyzer()
    fake = [
        ("PERSON", r"(?<=S\.)A\.", 0.85),  # „A.” z „S.A.”
        ("LOCATION", r"\bn\.(?= med)", 0.85),  # „n.” z „dr n. med.”
        ("PERSON", r"\bS\.A\.", 0.85),
        ("DATE_TIME", r"(?<=-)2019(?=-)", 0.85),  # rok w numerze aktu
        ("PERSON", r"(?<=-)nowak\b", 0.85),  # nazwisko w loginie AD
    ]
    for i, (entity, regex, score) in enumerate(fake):
        engine.registry.add_recognizer(
            PatternRecognizer(
                supported_entity=entity,
                patterns=[Pattern(f"udawany NER {i}", regex, score)],
                supported_language="pl",
                name=f"FakeNer{i}",
            )
        )
    return engine


def test_abbreviations_are_not_person_or_place(noisy_analyzer: AnalyzerEngine) -> None:
    text = "Pracodawca: Example S.A., kierownik dr n. med. Jan Kowalski."
    found = [(d.entity_type, d.text) for d in service.analyze(noisy_analyzer, text, PROFILE)]
    assert not [f for f in found if f[0] in {"PERSON", "LOCATION"}], found


@pytest.mark.parametrize(
    ("text", "whole", "entity"),
    [
        ("Notatka nr DE-BE-2019-4412 z dnia", "DE-BE-2019-4412", "DOCUMENT_NUMBER"),
        ("login AD: CORP\\k.kowalska-nowak.", "CORP\\k.kowalska-nowak", "USER_LOGIN"),
        ("GA_ID: GA1.2.1234567890.1700000000", "GA1.2.1234567890.1700000000", "ONLINE_ID"),
    ],
)
def test_identifier_detected_whole_without_fragments(
    noisy_analyzer: AnalyzerEngine, text: str, whole: str, entity: str
) -> None:
    found = [(d.entity_type, d.text) for d in service.analyze(noisy_analyzer, text, PROFILE)]
    assert found == [(entity, whole)]


def test_ga_id_parts_are_not_phone_numbers(analyzer: AnalyzerEngine) -> None:
    text = "GA_ID: GA1.2.1234567890.1700000000"
    low = PROFILE.model_copy(update={"score_threshold": 0.0})
    found = {d.entity_type for d in service.analyze(analyzer, text, low)}
    assert "PHONE_NUMBER" not in found


def test_initial_with_surname_still_person() -> None:
    assert service._is_abbreviation("A.")
    assert service._is_abbreviation("n.")
    assert service._is_abbreviation("S.A.")
    assert service._is_abbreviation("n. med.")
    assert not service._is_abbreviation("J. Kowalski")
    assert not service._is_abbreviation("Kraków")

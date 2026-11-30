import pytest
from presidio_analyzer import AnalyzerEngine

from app.recognizers.pl import checksums

# Wartości poprawne (sumy kontrolne sprawdzone) i ich wersje z błędną cyfrą kontrolną.
VALID_NIP = "123-456-32-18"  # NIP z poprawną sumą kontrolną
VALID_REGON9 = "012100784"
VALID_ID_CARD = "ABA300000"
VALID_NRB = "61 1090 1014 0000 0712 1981 2874"


def _make_passport(prefix: str, rest: str) -> str:
    """Dobiera cyfrę kontrolną paszportu (3. pozycja) dla podanych liter i 6 cyfr."""
    for d in "0123456789":
        code = prefix + d + rest
        if checksums.passport_valid(code):
            return code
    raise AssertionError


def _types(analyzer: AnalyzerEngine, text: str, threshold: float = 0.35) -> set[str]:
    return {r.entity_type for r in analyzer.analyze(text, language="pl", score_threshold=threshold)}


def test_checksums_valid() -> None:
    assert checksums.nip_valid(VALID_NIP)
    assert checksums.nip_valid("PL1234563218")
    assert checksums.regon_valid(VALID_REGON9)
    assert checksums.id_card_valid(VALID_ID_CARD)
    assert checksums.nrb_valid(VALID_NRB)
    assert checksums.passport_valid(_make_passport("AA", "123456"))


@pytest.mark.parametrize(
    ("func", "value"),
    [
        (checksums.nip_valid, "123-456-32-19"),
        (checksums.regon_valid, "012100785"),
        (checksums.id_card_valid, "ABA300001"),
        (checksums.nrb_valid, "61 1090 1014 0000 0712 1981 2875"),
        (checksums.passport_valid, "AA0000001"),
        (checksums.regon_valid, "12345"),
    ],
)
def test_checksums_invalid(func, value: str) -> None:  # type: ignore[no-untyped-def]
    assert not func(value)


def test_regon14_requires_valid_regon9_prefix() -> None:
    base = VALID_REGON9 + "0000"
    full = next(base + d for d in "0123456789" if checksums.regon_valid(base + d))
    assert checksums.regon_valid(full)
    assert not checksums.regon_valid("012100785" + full[9:])


@pytest.mark.parametrize(
    ("text", "entity"),
    [
        (f"NIP firmy: {VALID_NIP}", "PL_NIP"),
        (f"REGON {VALID_REGON9}", "PL_REGON"),
        (f"Dowód osobisty nr {VALID_ID_CARD}", "PL_ID_CARD"),
        (f"Paszport {_make_passport('EA', '123456')}", "PL_PASSPORT"),
        (f"Proszę o przelew na rachunek {VALID_NRB}", "PL_NRB"),
        ("Numer KRS 0000123456", "PL_KRS"),
        ("ul. Długa 5, kod pocztowy 00-950 Warszawa", "PL_POSTAL_CODE"),
        ("Samochód o numerze rejestracyjnym WA 12345", "PL_VEHICLE_REGISTRATION"),
        ("Prawo jazdy nr 01234/17/1234", "PL_DRIVER_LICENSE"),
        ("Telefon: +48 600 123 456", "PHONE_NUMBER"),
        ("PESEL 44051401359", "PL_PESEL"),
    ],
)
def test_detected_in_context(analyzer: AnalyzerEngine, text: str, entity: str) -> None:
    assert entity in _types(analyzer, text)


@pytest.mark.parametrize(
    ("text", "entity"),
    [
        ("NIP firmy: 123-456-32-19", "PL_NIP"),
        ("rachunek 61 1090 1014 0000 0712 1981 2875", "PL_NRB"),
    ],
)
def test_wrong_checksum_not_detected(analyzer: AnalyzerEngine, text: str, entity: str) -> None:
    assert entity not in _types(analyzer, text, threshold=0.0)


@pytest.mark.parametrize(
    ("valid", "invalid", "entity"),
    [
        (f"Dowód osobisty nr {VALID_ID_CARD}", "Dowód osobisty nr ABA300001", "PL_ID_CARD"),
        ("PESEL 44051401359", "PESEL 44051401358", "PL_PESEL"),
    ],
)
def test_wrong_checksum_is_uncertain(
    analyzer: AnalyzerEngine, valid: str, invalid: str, entity: str
) -> None:
    """Dowód, paszport, PESEL, karta: błędna suma daje wykrycie niepewne (niższy wynik)."""

    def score(text: str) -> float:
        found = analyzer.analyze(text, language="pl", score_threshold=0.0)
        return max((r.score for r in found if r.entity_type == entity), default=0.0)

    assert 0.35 <= score(invalid) < score(valid)


def test_context_raises_score(analyzer: AnalyzerEngine) -> None:
    def score(text: str) -> float:
        return max(
            (r.score for r in analyzer.analyze(text, language="pl") if r.entity_type == "PL_KRS"),
            default=0.0,
        )

    assert score("Numer KRS 0000123456") > score("Liczba 0000123456")


def test_postal_code_without_context_is_low(analyzer: AnalyzerEngine) -> None:
    assert "PL_POSTAL_CODE" not in _types(analyzer, "Wynik meczu 12-345", threshold=0.4)

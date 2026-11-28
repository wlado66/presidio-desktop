"""Polskie rozpoznawacze danych osobowych (uzupełnienie PESEL z Presidio)."""

from presidio_analyzer import EntityRecognizer, Pattern, PatternRecognizer
from presidio_analyzer.predefined_recognizers import PhoneRecognizer

from app.recognizers.pl import checksums


class _PlPatternRecognizer(PatternRecognizer):
    ENTITY = ""
    PATTERNS: list[Pattern] = []
    CONTEXT: list[str] = []

    def __init__(self, supported_language: str = "pl") -> None:
        super().__init__(
            supported_entity=self.ENTITY,
            patterns=self.PATTERNS,
            context=self.CONTEXT,
            supported_language=supported_language,
            name=type(self).__name__,
        )


class PlNipRecognizer(_PlPatternRecognizer):
    ENTITY = "PL_NIP"
    PATTERNS = [
        Pattern("NIP (myślniki)", r"\b(?:PL)?\d{3}-\d{3}-\d{2}-\d{2}\b", 0.5),
        Pattern("NIP (myślniki 2)", r"\b(?:PL)?\d{3}-\d{2}-\d{2}-\d{3}\b", 0.5),
        Pattern("NIP (ciągły)", r"\b(?:PL)?\d{10}\b", 0.3),
    ]
    CONTEXT = ["nip", "podatkowy", "podatnika", "vat"]

    def validate_result(self, pattern_text: str) -> bool:
        return checksums.nip_valid(pattern_text)


class PlRegonRecognizer(_PlPatternRecognizer):
    ENTITY = "PL_REGON"
    PATTERNS = [
        Pattern("REGON 14", r"\b\d{14}\b", 0.3),
        Pattern("REGON 9", r"\b\d{9}\b", 0.1),
    ]
    CONTEXT = ["regon"]

    def validate_result(self, pattern_text: str) -> bool:
        return checksums.regon_valid(pattern_text)


class PlIdCardRecognizer(_PlPatternRecognizer):
    ENTITY = "PL_ID_CARD"
    PATTERNS = [Pattern("Dowód osobisty", r"\b[A-Z]{3}\s?\d{6}\b", 0.5)]
    CONTEXT = ["dowód", "dowodu", "osobisty", "osobistego", "seria", "numer"]

    def validate_result(self, pattern_text: str) -> bool:
        return checksums.id_card_valid(pattern_text)


class PlPassportRecognizer(_PlPatternRecognizer):
    ENTITY = "PL_PASSPORT"
    PATTERNS = [Pattern("Paszport", r"\b[A-Z]{2}\s?\d{7}\b", 0.5)]
    CONTEXT = ["paszport", "paszportu"]

    def validate_result(self, pattern_text: str) -> bool:
        return checksums.passport_valid(pattern_text)


class PlNrbRecognizer(_PlPatternRecognizer):
    ENTITY = "PL_NRB"
    PATTERNS = [
        Pattern("NRB (grupy)", r"\b\d{2}(?:\s\d{4}){6}\b", 0.6),
        Pattern("NRB (ciągły)", r"\b\d{26}\b", 0.5),
    ]
    CONTEXT = ["rachunek", "rachunku", "konto", "konta", "nrb", "przelew", "bank"]

    def validate_result(self, pattern_text: str) -> bool:
        return checksums.nrb_valid(pattern_text)


class PlKrsRecognizer(_PlPatternRecognizer):
    """KRS nie ma sumy kontrolnej – wysoki wynik tylko z kontekstem."""

    ENTITY = "PL_KRS"
    PATTERNS = [Pattern("KRS", r"\b0{3}\d{7}\b", 0.2)]
    CONTEXT = ["krs", "rejestru", "sądowego"]


class PlPostalCodeRecognizer(_PlPatternRecognizer):
    ENTITY = "PL_POSTAL_CODE"
    PATTERNS = [Pattern("Kod pocztowy", r"\b\d{2}-\d{3}\b", 0.3)]
    CONTEXT = ["kod", "pocztowy", "ul", "ulica", "adres", "zamieszkały", "zamieszkała", "poczta"]


class PlVehicleRegistrationRecognizer(_PlPatternRecognizer):
    """Tablice rejestracyjne – bez kontekstu zbyt wiele fałszywych trafień, stąd niski wynik."""

    ENTITY = "PL_VEHICLE_REGISTRATION"
    PATTERNS = [
        Pattern(
            "Nr rejestracyjny",
            r"\b[A-Z]{2,3}\s?(?=[0-9A-Z]{4,5}\b)(?=[A-Z]*\d)[0-9A-Z]{4,5}\b",
            0.1,
        )
    ]
    CONTEXT = ["rejestracyjny", "rejestracyjnym", "rej", "pojazd", "pojazdu", "samochód", "auto"]


class PlDriverLicenseRecognizer(_PlPatternRecognizer):
    ENTITY = "PL_DRIVER_LICENSE"
    PATTERNS = [Pattern("Prawo jazdy", r"\b\d{5}/\d{2}/\d{4}\b", 0.4)]
    CONTEXT = ["prawo", "jazdy", "prawa"]


def polish_recognizers() -> list[EntityRecognizer]:
    """Wszystkie polskie rozpoznawacze dodawane do silnika."""
    return [
        PlNipRecognizer(),
        PlRegonRecognizer(),
        PlIdCardRecognizer(),
        PlPassportRecognizer(),
        PlNrbRecognizer(),
        PlKrsRecognizer(),
        PlPostalCodeRecognizer(),
        PlVehicleRegistrationRecognizer(),
        PlDriverLicenseRecognizer(),
        PhoneRecognizer(
            supported_language="pl",
            supported_regions=("PL",),
            context=["tel", "telefon", "telefonu", "komórka", "kom", "numer"],
            name="PlPhoneRecognizer",
        ),
    ]


POLISH_ENTITIES = sorted(
    {e for r in polish_recognizers() for e in r.supported_entities} | {"PL_PESEL"}
)

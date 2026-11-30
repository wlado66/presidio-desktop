"""Polskie rozpoznawacze danych osobowych (uzupełnienie Presidio)."""

from presidio_analyzer import AnalyzerEngine, EntityRecognizer, Pattern
from presidio_analyzer.predefined_recognizers import PhoneRecognizer

from app.recognizers.pl import checksums
from app.recognizers.pl.base import PlRegexRecognizer
from app.recognizers.pl.extra import extra_recognizers
from app.recognizers.pl.special import special_category_recognizers

# Wynik wykrycia z błędną sumą kontrolną: poniżej domyślnego progu profilu (0,35),
# a ze słowem kontekstowym (np. „PESEL”, „paszport”) około 0,65, czyli do przeglądu.
UNCERTAIN = 0.3

# Kompatybilność: wcześniejsza nazwa klasy bazowej.
_PlPatternRecognizer = PlRegexRecognizer


class PlPeselChecksumRecognizer(PlRegexRecognizer):
    """Zastępuje rozpoznawacz PESEL z Presidio: błędna suma = wykrycie niepewne, nie brak.

    Klasa ma inną nazwę niż w Presidio (Presidio wyszukuje klasy po nazwie), a rozpoznawacz
    tę samą: „PlPeselRecognizer”.
    """

    NAME = "PlPeselRecognizer"
    ENTITY = "PL_PESEL"
    PATTERNS = [Pattern("PESEL", r"(?<![\d-])\d{11}(?![\d-])", 0.4)]
    CONTEXT = ["pesel", "peselu", "numer", "identyfikacyjny"]
    UNCERTAIN_SCORE = UNCERTAIN

    def checksum(self, value: str) -> bool | None:
        return checksums.pesel_valid(value)


class PlNipRecognizer(PlRegexRecognizer):
    ENTITY = "PL_NIP"
    PATTERNS = [
        Pattern("NIP (myślniki)", r"\b(?:PL)?\d{3}-\d{3}-\d{2}-\d{2}\b", 0.5),
        Pattern("NIP (myślniki 2)", r"\b(?:PL)?\d{3}-\d{2}-\d{2}-\d{3}\b", 0.5),
        Pattern("NIP (ciągły)", r"\b(?:PL)?\d{10}\b", 0.3),
    ]
    CONTEXT = ["nip", "podatkowy", "podatnika", "vat"]

    def checksum(self, value: str) -> bool | None:
        return checksums.nip_valid(value)


class PlRegonRecognizer(PlRegexRecognizer):
    ENTITY = "PL_REGON"
    PATTERNS = [
        Pattern("REGON 14", r"\b\d{14}\b", 0.3),
        Pattern("REGON 9", r"\b\d{9}\b", 0.1),
    ]
    CONTEXT = ["regon"]

    def checksum(self, value: str) -> bool | None:
        return checksums.regon_valid(value)


class PlIdCardRecognizer(PlRegexRecognizer):
    """Dowód osobisty: 3 wielkie litery + 6 cyfr (np. „ABA 300000”)."""

    ENTITY = "PL_ID_CARD"
    PATTERNS = [Pattern("Dowód osobisty", r"(?-i:\b[A-Z]{3}\s?\d{6}\b)", 0.5)]
    CONTEXT = ["dowód", "dowodu", "osobisty", "osobistego", "seria", "numer"]
    UNCERTAIN_SCORE = UNCERTAIN

    def checksum(self, value: str) -> bool | None:
        return checksums.id_card_valid(value)


class PlPassportRecognizer(PlRegexRecognizer):
    """Paszport: 2 wielkie litery + 7 cyfr (np. „EA 1234567”)."""

    ENTITY = "PL_PASSPORT"
    PATTERNS = [Pattern("Paszport", r"(?-i:\b[A-Z]{2}\s?\d{7}\b)", 0.5)]
    CONTEXT = ["paszport", "paszportu", "paszportem", "passport"]
    UNCERTAIN_SCORE = UNCERTAIN

    def checksum(self, value: str) -> bool | None:
        return checksums.passport_valid(value)


class PlNrbRecognizer(PlRegexRecognizer):
    ENTITY = "PL_NRB"
    PATTERNS = [
        Pattern("NRB (grupy)", r"\b\d{2}(?:\s\d{4}){6}\b", 0.6),
        Pattern("NRB (ciągły)", r"\b\d{26}\b", 0.5),
    ]
    CONTEXT = ["rachunek", "rachunku", "konto", "konta", "nrb", "przelew", "bank"]

    def checksum(self, value: str) -> bool | None:
        return checksums.nrb_valid(value)


class PlKrsRecognizer(PlRegexRecognizer):
    """KRS nie ma sumy kontrolnej – wysoki wynik tylko z kontekstem."""

    ENTITY = "PL_KRS"
    PATTERNS = [Pattern("KRS", r"\b0{3}\d{7}\b", 0.2)]
    CONTEXT = ["krs", "rejestru", "sądowego"]


class PlPostalCodeRecognizer(PlRegexRecognizer):
    ENTITY = "PL_POSTAL_CODE"
    PATTERNS = [Pattern("Kod pocztowy", r"(?<![\w-])\d{2}-\d{3}(?![\w-])", 0.3)]
    CONTEXT = ["kod", "pocztowy", "ul", "ulica", "adres", "zamieszkały", "zamieszkała", "poczta"]


class PlVehicleRegistrationRecognizer(PlRegexRecognizer):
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


class PlDriverLicenseRecognizer(PlRegexRecognizer):
    ENTITY = "PL_DRIVER_LICENSE"
    PATTERNS = [Pattern("Prawo jazdy", r"\b\d{5}/\d{2}/\d{4}\b", 0.4)]
    CONTEXT = ["prawo", "jazdy", "prawa"]


def polish_recognizers() -> list[EntityRecognizer]:
    """Wszystkie polskie rozpoznawacze dodawane do silnika (też dane szczególnej kategorii)."""
    return [
        PlPeselChecksumRecognizer(),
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
        *extra_recognizers(),
        *special_category_recognizers(),
    ]


def register_polish(analyzer: AnalyzerEngine) -> None:
    """Dodaje polskie rozpoznawacze; wbudowany PESEL z Presidio zastępuje własnym."""
    analyzer.registry.remove_recognizer("PlPeselRecognizer", language="pl")
    for recognizer in polish_recognizers():
        analyzer.registry.add_recognizer(recognizer)


POLISH_ENTITIES = sorted({e for r in polish_recognizers() for e in r.supported_entities})

"""Identyfikatory spoza listy polskich numerów urzędowych.

Komunikatory, karty płatnicze (numer, ważność, CVV), numery medyczne (PWZ, księga SOR,
legitymacja), identyfikatory biometryczne i techniczne (numer seryjny, sesja/cookie,
Google Analytics, klucze SSH, login AD), współrzędne GPS i numery aktów/spraw.

Wzorce ze słowem kluczowym (np. „CVV:”, „skype:”) mają wartość w grupie `v`: wykryciem
jest sama wartość, a wynik jest wysoki, bo słowo kluczowe jest częścią dopasowania.
"""

from __future__ import annotations

from presidio_analyzer import EntityRecognizer, Pattern

from app.recognizers.pl import checksums
from app.recognizers.pl.base import PlRegexRecognizer

UNCERTAIN = 0.3
_SEP = r"\s*(?:[:=#]|nr\.?|numer)?\s*"  # „PWZ: 123”, „PWZ nr 123”, „PWZ 123”


class MessengerRecognizer(PlRegexRecognizer):
    ENTITY = "MESSENGER_ID"
    PATTERNS = [
        Pattern("Skype (live:)", r"(?<![\w.])live:[.\w-]*\w", 0.9),
        Pattern(
            "Komunikator: login",
            r"\b(?:skype|teams|signal|telegram|whats\s?app|discord|jabber|xmpp|gadu-gadu|gg|"
            r"messenger|wire|threema)(?:\s+(?:id|login|nick|użytkownika))?\s*[:=]\s*"
            r"(?P<v>(?:live:)?@?[\w][\w.@+-]*\w)",
            0.85,
        ),
    ]
    CONTEXT = ["skype", "komunikator", "teams", "signal", "telegram", "login"]


class PaymentCardRecognizer(PlRegexRecognizer):
    """Numer karty (13–19 cyfr, ze spacjami lub myślnikami); suma Luhna.

    Błędna suma: wykrycie niepewne (literówka, numer fikcyjny w piśmie), ze słowem
    „karta” powyżej progu.
    """

    ENTITY = "CREDIT_CARD"
    PATTERNS = [
        Pattern(
            "Karta (grupy po 4)", r"(?<![\d-])\d{4}(?:[ -]\d{4}){3}(?:[ -]\d{1,3})?(?![\d-])", 0.4
        ),
        Pattern("Karta (ciągła)", r"(?<!\d)(?:\d{13}|\d{15,16}|\d{19})(?!\d)", 0.2),
        Pattern("Karta Amex", r"(?<![\d-])3[47]\d{2}[ -]\d{6}[ -]\d{5}(?![\d-])", 0.4),
    ]
    CONTEXT = [
        "karta",
        "karty",
        "kartą",
        "kartę",
        "płatnicza",
        "płatniczej",
        "kredytowa",
        "visa",
        "mastercard",
        "debetowa",
        "card",
    ]
    UNCERTAIN_SCORE = UNCERTAIN

    def checksum(self, value: str) -> bool | None:
        return checksums.luhn_valid(value)


class CardExpiryRecognizer(PlRegexRecognizer):
    ENTITY = "CARD_EXPIRY"
    PATTERNS = [
        Pattern(
            "Ważność karty",
            r"\b(?:ważn\w*(?:\s+karty)?(?:\s+do)?|data\s+ważności|exp(?:iry|\.)?|valid\s+thru|"
            r"termin\s+ważności)\s*[:=]?\s*(?P<v>(?:0[1-9]|1[0-2])\s?[/.-]\s?(?:\d{2}|20\d{2}))\b",
            0.85,
        )
    ]
    CONTEXT = ["karta", "karty", "ważna", "ważności"]


class CardCvvRecognizer(PlRegexRecognizer):
    ENTITY = "CARD_CVV"
    PATTERNS = [
        Pattern(
            "CVV/CVC",
            r"\b(?:CVV2?|CVC2?|CID|kod\s+(?:CVV2?|CVC2?|zabezpieczający|bezpieczeństwa)"
            r"(?:\s+karty)?)\s*[:=]?\s*(?P<v>\d{3,4})\b",
            0.9,
        )
    ]


class PlMedicalLicenseRecognizer(PlRegexRecognizer):
    """Numer prawa wykonywania zawodu (lekarz, pielęgniarka): 7 cyfr; suma kontrolna NIL."""

    ENTITY = "PL_MEDICAL_LICENSE"
    PATTERNS = [
        Pattern(
            "PWZ ze słowem kluczowym",
            r"\b(?:N?PWZ|prawa\s+wykonywania\s+zawodu|nr\s+prawa\s+wyk\.?\s+zaw\.?)"
            + _SEP
            + r"(?P<v>\d{7}[A-Z]?)\b",
            0.7,
        )
    ]
    CONTEXT = ["pwz", "lekarz", "lekarza", "zawodu", "pielęgniarka", "lek"]
    UNCERTAIN_SCORE = 0.5  # ze słowem kluczowym w dopasowaniu: do przeglądu

    def checksum(self, value: str) -> bool | None:
        digits = value[:7]
        if value[-1:].isalpha():  # pielęgniarki i położne: 7 cyfr + litera, bez sumy NIL
            return None
        return checksums.pwz_valid(digits)


class OtherIdCardRecognizer(PlRegexRecognizer):
    """Legitymacja (studencka, służbowa, emeryta, szkolna…): numer po słowie „legitymacja”."""

    ENTITY = "PL_OTHER_ID"
    PATTERNS = [
        Pattern(
            "Nr legitymacji",
            r"\blegitymacj\w*(?:\s+(?!nr\b|numer\b)(?-i:[a-ząćęłńóśźż]+)){0,2}"
            + _SEP
            + r"(?P<v>(?<![A-Za-z])(?-i:[A-Z]{1,4})[-/ ]?\d{2,10}(?:/\d{2,4})?|\d{3,10}"
            r"(?:/\d{2,4})?)\b",
            0.85,
        ),
        Pattern(
            "Nr identyfikatora / karty służbowej",
            r"\b(?:identyfikator\w*\s+służbow\w*|karta\s+służbow\w*|nr\s+służbow\w*|"
            r"nr\s+ewidencyjn\w*)" + _SEP + r"(?P<v>(?-i:[A-Z]{0,4})-?\d{3,10})\b",
            0.8,
        ),
    ]


class MedicalRecordRecognizer(PlRegexRecognizer):
    """Numery dokumentacji medycznej: księga główna SOR/izby przyjęć, historia choroby."""

    ENTITY = "MEDICAL_RECORD"
    PATTERNS = [
        Pattern(
            "Księga SOR / izby przyjęć",
            r"\bksięg\w*(?:\s+(?:główn\w*|przyjęć|oddziałow\w*))*(?:\s+(?:SOR|izby\s+przyjęć|"
            r"szpitaln\w*\s+oddział\w*\s+ratunkow\w*))?"
            + _SEP
            + r"(?P<v>(?-i:[A-Z]{0,4})[/-]?\d[\d/.-]{1,20}\d)\b",
            0.85,
        ),
        Pattern(
            "Historia choroby",
            r"\b(?:historii|historia)\s+choroby" + _SEP + r"(?P<v>[\w/-]*\d[\w/-]*)",
            0.85,
        ),
        Pattern(
            "Nr pacjenta",
            r"\b(?:nr|numer|ID|identyfikator)\s+pacjent\w*\s*[:=#]?\s*(?P<v>[\w/-]*\d[\w/-]*)",
            0.85,
        ),
    ]


class BiometricRecognizer(PlRegexRecognizer):
    ENTITY = "BIOMETRIC_ID"
    PATTERNS = [
        Pattern("BIO-XX-nnn", r"(?-i:\bBIO-[A-Z]{2}-\d{3,}\b)", 0.9),
        Pattern(
            "Identyfikator biometryczny",
            r"\b(?:identyfikator|szablon|wzorzec|ID|dane|odcisk\w*)\s+(?:biometryczn\w*|"
            r"linii\s+papilarnych|palca|twarzy|tęczówki)\s*[:=#]?\s*(?P<v>[\w-]*\d[\w-]*)",
            0.85,
        ),
    ]
    CONTEXT = ["biometryczny", "biometryczne", "biometrii", "odcisk"]


class DeviceSerialRecognizer(PlRegexRecognizer):
    ENTITY = "DEVICE_ID"
    PATTERNS = [
        Pattern(
            "Numer seryjny",
            r"(?:\b(?:numer|nr)\s+(?:seryjny|ser\.|fabryczny)\w*(?:\s+(?-i:[a-ząćęłńóśźż]+)){0,2}"
            r"|\bserial(?:\s+number|\s+no\.?)?|(?-i:\bS/?N\b))\s*[:=#]?\s*"
            r"(?P<v>(?-i:[A-Z0-9])[A-Za-z0-9-]{4,30}\w)",
            0.85,
        ),
        Pattern("IMEI", r"\bIMEI\s*[:=#]?\s*(?P<v>\d{15})\b", 0.9),
    ]


class SessionIdRecognizer(PlRegexRecognizer):
    ENTITY = "SESSION_ID"
    PATTERNS = [
        Pattern(
            "Sesja / cookie",
            r"\b(?:session[_ -]?id|sessionid|PHPSESSID|JSESSIONID|ASP\.NET_SessionId|connect\.sid|"
            r"sid|session|cookie(?:\s+id)?|identyfikator\s+sesji|id\s+sesji|token(?:\s+sesji)?|"
            r"plik\w*\s+cookie)\s*[:=]\s*(?P<v>[A-Za-z0-9%+/._-]{8,}[A-Za-z0-9=])",
            0.85,
        )
    ]


class GoogleAnalyticsRecognizer(PlRegexRecognizer):
    """Identyfikator klienta Google Analytics w całości (np. GA1.2.1234567890.1700000000)."""

    ENTITY = "ONLINE_ID"
    PATTERNS = [
        Pattern("Cookie _ga", r"(?-i:\bGA\d\.\d(?:\.\d{1,12}){2,3}\b)", 0.95),
        Pattern(
            "Client ID (GA)",
            r"\b(?:ga[_ ]?id|_ga|client[_ ]?id|cid|google\s+analytics\s+id)\s*[:=]\s*"
            r"(?P<v>(?:GA\d\.\d\.)?\d{5,12}\.\d{9,11})\b",
            0.95,
        ),
        Pattern(
            "Identyfikator reklamowy (GAID/IDFA)",
            r"\b(?:GAID|IDFA|AAID|advertising\s+id)"
            r"\s*[:=]\s*(?P<v>[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})",
            0.9,
        ),
    ]


class SshKeyRecognizer(PlRegexRecognizer):
    ENTITY = "SSH_KEY"
    PATTERNS = [
        Pattern(
            "Klucz publiczny SSH",
            r"\b(?:ssh-(?:rsa|ed25519|dss)|ecdsa-sha2-nistp(?:256|384|521)|"
            r"sk-ssh-ed25519@openssh\.com)\s+AAAA[0-9A-Za-z+/]{20,}={0,3}(?:\s+[\w.-]+@[\w.-]+)?",
            0.95,
        ),
        Pattern("Odcisk SHA256", r"\bSHA256:[A-Za-z0-9+/]{43}=?", 0.9),
        Pattern("Odcisk MD5", r"(?<![\w:])(?:MD5:)?(?:[0-9a-f]{2}:){15}[0-9a-f]{2}(?![\w:])", 0.85),
        Pattern(
            "Klucz prywatny",
            r"-----BEGIN (?:OPENSSH |RSA |EC |DSA )?PRIVATE KEY-----.*?-----END "
            r"(?:OPENSSH |RSA |EC |DSA )?PRIVATE KEY-----",
            1.0,
        ),
    ]


_DEG = r"\d{1,3}(?:[.,]\d+)?\s?°"
_DMS = r"\d{1,3}\s?°\s?\d{1,2}(?:[.,]\d+)?\s?['′’]\s?(?:\d{1,2}(?:[.,]\d+)?\s?(?:[\"″”]|'')\s?)?"
_DEC = r"[-+−]?\d{1,3}[.,]\d{3,}\s?°?"


class GpsRecognizer(PlRegexRecognizer):
    """Współrzędne: para (szerokość i długość) w całości albo pojedyncza wartość z etykietą."""

    ENTITY = "GPS_COORDINATES"
    PATTERNS = [
        Pattern(
            "Para DMS",
            rf"(?<!\w)(?:[NS]\s?)?{_DMS}\s?[NS]?\s*[,;]?\s*(?:[EW]\s?)?{_DMS}\s?[EW]?(?!\w)",
            0.9,
        ),
        Pattern(
            "Para dziesiętna z półkulami",
            rf"(?<!\w)(?:[NS]\s?{_DEC}|{_DEC}\s?[NS])\s*[,;]?\s*(?:[EW]\s?{_DEC}|{_DEC}\s?[EW])(?!\w)",
            0.9,
        ),
        Pattern(
            "Para dziesiętna",
            r"(?<![\w.,])[-+−]?\d{1,2}[.,]\d{4,}°?\s*[,;]\s*[-+−]?\d{1,3}[.,]\d{4,}°?(?![\w.])",
            0.5,
        ),
        Pattern(
            "Wartość z etykietą",
            rf"\b(?:szerokoś\w*|długoś\w*|lat(?:itude)?|lon(?:gitude)?|lng)(?:\s+geograficzn\w*)?"
            rf"\s*[:=]?\s*(?P<v>{_DMS}\s?[NSEW]?|{_DEC}\s?[NSEW]?|{_DEG}\s?[NSEW]?)",
            0.85,
        ),
        Pattern("Geo URI", r"\bgeo:[-+]?\d{1,2}\.\d+,[-+]?\d{1,3}\.\d+", 0.9),
    ]
    CONTEXT = ["gps", "współrzędne", "współrzędnych", "lokalizacja", "położenie", "geolokalizacja"]


class UserLoginRecognizer(PlRegexRecognizer):
    """Login domenowy (DOMENA\\użytkownik) w całości oraz login po słowie „login”."""

    ENTITY = "USER_LOGIN"
    PATTERNS = [
        Pattern(
            "DOMENA\\login",
            r"(?<![\w\\:])(?-i:[A-Z][A-Z0-9-]{1,14})\\[A-Za-z0-9][\w.-]{0,63}\w",
            0.9,
        ),
        Pattern(
            "domena\\login",
            r"(?<![\w\\:.])[a-z][\w-]{1,14}\\[A-Za-z0-9][\w.-]{0,63}\w",
            0.4,
        ),
        Pattern(
            "Login ze słowem kluczowym",
            r"\b(?:login|nazwa\s+użytkownika|username|user|konto\s+(?:AD|domenowe)|"
            r"sAMAccountName|UPN)\s*(?:AD\s*)?[:=]\s*(?P<v>[\w][\w.\\@-]{1,63}\w)",
            0.8,
        ),
    ]
    CONTEXT = ["login", "konto", "użytkownik", "domena", "domenowy", "ad"]


class DocumentNumberRecognizer(PlRegexRecognizer):
    """Numery aktów, spraw, dokumentów złożone z członów (np. DE-BE-2019-4412) – w całości.

    Bez tego rozpoznawacze daty lub telefonu zaznaczają tylko fragment (np. „2019”).
    """

    ENTITY = "DOCUMENT_NUMBER"
    PATTERNS = [
        Pattern(
            "Numer z członów",
            r"(?-i:(?<![\w/.-])(?!BIO-)(?=[A-Z0-9/.-]*\d)[A-Z]{1,6}(?:[-/.][A-Z0-9]{1,10}){2,6}"
            r"(?![\w/-]))",
            0.5,
        ),
        Pattern(
            "Sygnatura akt",
            r"\b(?:sygn\.?(?:\s+akt)?|sygnatura(?:\s+akt)?|znak\s+sprawy|nr\s+sprawy)\s*[:=]?\s*"
            r"(?P<v>(?-i:[IVX]{1,4}\s+)?(?-i:[A-Z][A-Za-z]{0,5})(?:\s?[A-Z][a-z]{0,3})?\s+"
            r"\d{1,6}/\d{2,4}|[\w.]*\d[\w./-]*\d)",
            0.85,
        ),
    ]
    CONTEXT = ["akt", "aktu", "sygn", "sygnatura", "sprawy", "numer", "nr", "znak", "dokumentu"]


def extra_recognizers() -> list[EntityRecognizer]:
    return [
        MessengerRecognizer(),
        PaymentCardRecognizer(),
        CardExpiryRecognizer(),
        CardCvvRecognizer(),
        PlMedicalLicenseRecognizer(),
        OtherIdCardRecognizer(),
        MedicalRecordRecognizer(),
        BiometricRecognizer(),
        DeviceSerialRecognizer(),
        SessionIdRecognizer(),
        GoogleAnalyticsRecognizer(),
        SshKeyRecognizer(),
        GpsRecognizer(),
        UserLoginRecognizer(),
        DocumentNumberRecognizer(),
    ]

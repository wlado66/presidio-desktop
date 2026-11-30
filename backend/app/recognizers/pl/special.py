"""Dane szczególnej kategorii (art. 9 RODO): zdrowie, wyznanie, związki zawodowe,
poglądy polityczne, orientacja seksualna.

Słowniki rdzeni z dowolną końcówką (odmiana polska). Wykrycia mają wyjaśnienie
„do przeglądu”: samo słowo (np. nazwa choroby w akcie prawnym) nie zawsze jest daną
osobową; decyduje użytkownik. Grupa jest domyślnie włączona w profilach
(`ProfileData.special_categories`).
"""

from __future__ import annotations

from presidio_analyzer import EntityRecognizer, Pattern

from app.recognizers.pl.base import PlRegexRecognizer, words

NOTE = "Dane szczególnej kategorii (art. 9 RODO): sprawdź, czy dotyczą konkretnej osoby."

_DISEASES = words(
    "cukrzyc",
    "nadciśnieni",
    "astm",
    "depresj",
    "schizofreni",
    "chorob\\w*\\s+afektywn",
    "nowotw[oó]r",
    "rak\\s+(?:płuc|piersi|jelita|prostaty|szyjki)",
    "białacz",
    "chłoniak",
    "HIV",
    "AIDS",
    "WZW",
    "żółtacz",
    "gruźlic",
    "padaczk",
    "epileps",
    "stwardnieni\\w*\\s+rozsian",
    "chorob\\w*\\s+(?:Alzheimera|Parkinsona|Leśniowskiego|Crohna|Hashimoto|wieńcow|niedokrwienn)",
    "zawał",
    "udar\\w*\\s+mózg",
    "niewydolnoś\\w*\\s+(?:serca|nerek|krążenia)",
    "otyłoś",
    "alkoholizm",
    "uzależnieni\\w*\\s+od",
    "anoreksj",
    "bulimi",
    "autyzm",
    "ADHD",
    "zaburzeni\\w*\\s+(?:psychiczn|osobowości|lękow|afektywn)",
    "niepełnosprawnoś",
    "COVID",
    "zakażeni\\w*\\s+(?:wirusem|HIV|HCV|HBV)",
    "hemofili",
    "mukowiscydoz",
    "łuszczyc",
    "reumatoidaln",
    "toczeń",
    "toczni",
    "w\\s+ciąży",
    "poronieni",
    "kiłą",
    "kiła",
    "rzeżączk",
    "chlamydi",
    "kardiomiopati",
    "migotani\\w*\\s+przedsionków",
    "demencj",
    "otępieni",
)
_DRUGS = words(
    "metformin",
    "insulin",
    "sertralin",
    "fluoksetyn",
    "escitalopram",
    "citalopram",
    "paroksetyn",
    "wenlafaksyn",
    "duloksetyn",
    "mirtazapin",
    "trazodon",
    "kwetiapin",
    "olanzapin",
    "rysperydon",
    "aripiprazol",
    "klozapin",
    "haloperydol",
    "karbamazepin",
    "walproinian",
    "kwas\\w*\\s+walproin",
    "lewetyracetam",
    "lamotrygin",
    "pregabalin",
    "gabapentyn",
    "metoprolol",
    "bisoprolol",
    "ramipryl",
    "perindopryl",
    "amlodypin",
    "atorwastatyn",
    "rosuwastatyn",
    "warfaryn",
    "acenokumarol",
    "rywaroksaban",
    "apiksaban",
    "dabigatran",
    "metotreksat",
    "tamoksyfen",
    "lewotyroksyn",
    "euthyrox",
    "salbutamol",
    "budezonid",
    "prednizon",
    "deksametazon",
    "morfin",
    "tramadol",
    "oksykodon",
    "buprenorfin",
    "metadon",
    "fentanyl",
    "alprazolam",
    "lorazepam",
    "diazepam",
    "klonazepam",
    "zolpidem",
    "tenofowir",
    "emtrycytabin",
    "dolutegrawir",
    "ryfampicyn",
    "izoniazyd",
    "sildenafil",
    "metylofenidat",
)
_RELIGION = words(
    "katolik",
    "katoliczk",
    "katolicy",
    "rzymskokatolick",
    "grekokatolick",
    "prawosławn",
    "ewangelick",
    "ewangelik",
    "luteran",
    "kalwin",
    "protestan",
    "muzułma",
    "islamsk",
    "wyznawc",
    "judaizm",
    "żydowsk\\w*\\s+(?:wyznani|gmin)",
    "buddyst",
    "buddyzm",
    "hinduist",
    "hinduizm",
    "ateist",
    "ateizm",
    "agnosty",
    "bezwyznaniow",
    "zielonoświątkow",
    "adwentyst",
    "mariawi",
    "baptyst",
    "metodyst",
    "mormon",
    "(?:świadk\\w*|świadek)\\s+Jehowy",
    "apostazj",
)
_ORIENTATION = (
    words(
        "homoseksualn",
        "heteroseksualn",
        "biseksualn",
        "aseksualn",
        "panseksualn",
        "lesbijk",
        "LGBT",
        "orientacj\\w*\\s+seksualn",
        "transpłciow",
        "interpłciow",
        "niebinarn",
        "queer",
        "tożsamoś\\w*\\s+płciow",
    )
    + r"|(?<!\w)gej(?:em|a|owi|e|ów|ami|ach)?(?!\w)"
)
_MEMBER = (
    r"(?:członek|członk\w*|przynależ\w*|działacz\w*|sympaty\w*|należy|należąc\w*|"
    r"zapisał\w*\s+się|wstąpił\w*)\s+(?:do\s+)?(?:\w+\s+){0,3}?"
)


class HealthRecognizer(PlRegexRecognizer):
    ENTITY = "HEALTH_DATA"
    PATTERNS = [
        Pattern("Choroba", _DISEASES, 0.55),
        Pattern("Lek", _DRUGS, 0.55),
        Pattern(
            "Lek z dawką",
            r"(?-i:\b[A-Z][a-ząćęłńóśźż]{3,})\s+\d+(?:[.,]\d+)?\s?"
            r"(?:mg|mcg|µg|μg|j\.\s?m\.|IU|ml)\b",
            0.5,
        ),
        Pattern("ICD-10 (z kropką)", r"(?-i:\b[A-TV-Z]\d{2}\.\d{1,2}\b)", 0.4),
        Pattern("ICD-10", r"(?-i:\b[A-TV-Z]\d{2}\b)(?![.,]?\d)", 0.2),
        Pattern(
            "Kod ICD po etykiecie",
            r"\b(?:ICD(?:-10)?|rozpoznani\w*|diagnoz\w*|kod\s+choroby)\s*[:=]?\s*"
            r"(?P<v>(?-i:[A-TV-Z]\d{2}(?:\.\d{1,2})?))\b",
            0.85,
        ),
        Pattern(
            "Grupa krwi",
            r"\bgrup\w*\s+krwi\s*[:=]?\s*(?P<v>(?-i:AB|A|B|0)\s?(?:Rh\s?)?(?:\(?[+\-−]\)?|"
            r"\s?(?:plus|minus|dodatni\w*|ujemn\w*))?)",
            0.85,
        ),
        Pattern("Grupa krwi (Rh)", r"(?<!\w)(?-i:AB|A|B|0)\s?Rh\s?\(?[+\-−]\)?", 0.75),
        Pattern(
            "Wzrost",
            r"\b(?:wzrost\w*|wysokoś\w*\s+ciała)\s*[:=]?\s*(?P<v>\d{2,3}(?:[.,]\d)?\s?cm)\b",
            0.8,
        ),
        Pattern(
            "Waga",
            r"\b(?:wag\w*|mas\w*\s+ciała)\s*[:=]?\s*(?P<v>\d{2,3}(?:[.,]\d)?\s?kg)\b",
            0.8,
        ),
        Pattern("BMI", r"\bBMI\s*[:=]?\s*(?P<v>\d{2}(?:[.,]\d{1,2})?)", 0.8),
    ]
    CONTEXT = [
        "choroba",
        "chorobę",
        "choruje",
        "rozpoznanie",
        "diagnoza",
        "leczenie",
        "leczy",
        "przyjmuje",
        "lek",
        "leki",
        "pacjent",
        "pacjentka",
        "icd",
        "stan",
        "zdrowia",
    ]
    NOTE = NOTE


class ReligionRecognizer(PlRegexRecognizer):
    ENTITY = "RELIGION"
    PATTERNS = [
        Pattern("Wyznanie", _RELIGION, 0.5),
        Pattern(
            "Wyznanie po etykiecie",
            r"\b(?:wyznani\w*|religi\w*)\s*[:=]\s*(?P<v>[\wąćęłńóśźż-]+(?:\s+[\wąćęłńóśźż-]+)?)",
            0.85,
        ),
    ]
    CONTEXT = ["wyznanie", "wyznania", "religia", "wiara", "kościół", "wyznaje"]
    NOTE = NOTE


class TradeUnionRecognizer(PlRegexRecognizer):
    ENTITY = "TRADE_UNION"
    PATTERNS = [
        Pattern(
            "Członkostwo w związku",
            _MEMBER + r"(?:związk\w*\s+zawodow\w*|NSZZ|OPZZ|ZNP|FZZ)"
            r"(?:\s+[„\"][^”\"\n]{2,60}[”\"]|\s+(?-i:[A-ZŁŚŻŹĆ][\wąćęłńóśźż]+(?:\s+[A-ZŁŚŻŹĆ][\wąćęłńóśźż]+){0,3}))?",
            0.75,
        ),
        Pattern(
            "Nazwa związku",
            r"\bNSZZ\s*[„\"]?Solidarność[”\"]?(?:\s*80)?|(?-i:\bOPZZ\b|\bZNP\b|\bFZZ\b)|"
            r"Związ\w*\s+Nauczycielstwa\s+Polskiego|Forum\s+Związków\s+Zawodowych|"
            r"Sierpień\s+80|Inicjatyw\w*\s+Pracownicz\w*",
            0.35,
        ),
        Pattern("Związek zawodowy", r"\bzwiązk\w*\s+zawodow\w*", 0.3),
    ]
    CONTEXT = ["członek", "członkiem", "członkini", "przynależność", "związkowiec", "składka"]
    NOTE = NOTE


_PARTY_NAME = (
    r"Prawo\s+i\s+Sprawiedliwość|Platform\w*\s+Obywatelsk\w*|Koalicj\w*\s+Obywatelsk\w*|"
    r"Polskie\w*\s+Stronnictw\w*\s+Ludow\w*|Now\w*\s+Lewic\w*|Polsk\w*\s+2050|"
    r"(?-i:\bPiS\b|\bPSL\b|\bLewic\w*|\bKonfederacj\w*|\bRazem\b)"
)


class PoliticalRecognizer(PlRegexRecognizer):
    ENTITY = "POLITICAL_OPINION"
    PATTERNS = [
        Pattern(
            "Członkostwo w partii",
            _MEMBER + r"(?:partii|ugrupowani\w*|stronnictw\w*)(?:\s+(?:politycznej?|politycznego))?"
            r"(?:\s+[„\"][^”\"\n]{2,60}[”\"]|\s+(?-i:[A-ZŁŚŻŹĆ][\wąćęłńóśźż]*(?:\s+(?:i\s+)?"
            r"[A-ZŁŚŻŹĆ0-9][\wąćęłńóśźż]*){0,3}))?",
            0.75,
        ),
        Pattern(
            "Przynależność partyjna",
            r"\bprzynależnoś\w*\s+partyjn\w*(?:\s*[:=]\s*[^\n,.;]{2,60})?",
            0.7,
        ),
        Pattern("Poglądy polityczne", r"\bpogląd\w*\s+polityczn\w*", 0.5),
        Pattern("Nazwa partii", _PARTY_NAME, 0.3),
    ]
    CONTEXT = [
        "członek",
        "partii",
        "przynależność",
        "sympatyk",
        "działacz",
        "poglądy",
        "głosuje",
        "wyborca",
        "kandydat",
    ]
    NOTE = NOTE


class SexualOrientationRecognizer(PlRegexRecognizer):
    ENTITY = "SEXUAL_ORIENTATION"
    PATTERNS = [Pattern("Orientacja / tożsamość", _ORIENTATION, 0.6)]
    CONTEXT = ["orientacja", "orientacji", "seksualna", "partner", "partnerka"]
    NOTE = NOTE


SPECIAL_CATEGORY_ENTITIES = [
    "HEALTH_DATA",
    "RELIGION",
    "TRADE_UNION",
    "POLITICAL_OPINION",
    "SEXUAL_ORIENTATION",
]


def special_category_recognizers() -> list[EntityRecognizer]:
    return [
        HealthRecognizer(),
        ReligionRecognizer(),
        TradeUnionRecognizer(),
        PoliticalRecognizer(),
        SexualOrientationRecognizer(),
    ]

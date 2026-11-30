"""Schemat profilu anonimizacji (zapisywany jako JSON i eksportowany do YAML)."""

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

OperatorType = Literal["replace", "redact", "mask", "hash", "encrypt", "keep"]


class OperatorConfig(BaseModel):
    """Operator anonimizacji Presidio i jego parametry.

    replace: new_value · mask: masking_char, chars_to_mask, from_end · hash: hash_type.
    encrypt: klucz podawany przy anonimizacji, nigdy nie zapisywany w profilu.
    """

    type: OperatorType = "replace"
    params: dict[str, Any] = Field(default_factory=dict)

    @field_validator("params")
    @classmethod
    def _no_key_in_profile(cls, v: dict[str, Any]) -> dict[str, Any]:
        if "key" in v:
            raise ValueError("Klucz szyfrowania nie może być zapisany w profilu.")
        return v


class ProfileData(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    language: Literal["pl", "en"] = "pl"
    entities: list[str] | None = None  # None = wszystkie dostępne
    # Dane szczególnej kategorii (art. 9 RODO) jako osobna grupa, domyślnie włączona
    # niezależnie od listy `entities` (także w profilach zapisanych przed jej dodaniem).
    special_categories: bool = True
    score_threshold: float = Field(default=0.35, ge=0.0, le=1.0)
    default_operator: OperatorConfig = Field(default_factory=OperatorConfig)
    operators: dict[str, OperatorConfig] = Field(default_factory=dict)
    allow_list: list[str] = Field(default_factory=list)
    allow_list_match: Literal["exact", "regex"] = "exact"
    deny_list: list[str] = Field(default_factory=list)
    context: list[str] = Field(default_factory=list)
    return_decision_process: bool = True


class ProfileOut(ProfileData):
    id: int
    builtin: bool


BUILTIN_PROFILES: list[ProfileData] = [
    ProfileData(
        name="Pełna anonimizacja",
        description="Zastępuje każde wykrycie nazwą typu, np. <PERSON>.",
    ),
    ProfileData(
        name="Maskowanie",
        description="Zamienia znaki danych osobowych na gwiazdki.",
        default_operator=OperatorConfig(
            type="mask", params={"masking_char": "*", "chars_to_mask": 100, "from_end": False}
        ),
    ),
    ProfileData(
        name="Usuwanie",
        description="Usuwa dane osobowe z tekstu.",
        default_operator=OperatorConfig(type="redact"),
    ),
    ProfileData(
        name="Pseudonimizacja (skrót)",
        description="Zastępuje dane skrótem SHA-256: te same dane dają ten sam skrót.",
        default_operator=OperatorConfig(type="hash", params={"hash_type": "sha256"}),
    ),
    ProfileData(
        name="Akty prawne",
        description=(
            "Do zarządzeń, uchwał i uzasadnień przed publikacją w BIP: dane osób fizycznych, "
            "bez dat, kwot, nazw miejscowości i instytucji, które w aktach są jawne."
        ),
        entities=[
            "PERSON",
            "PL_PESEL",
            "PL_ID_CARD",
            "PL_PASSPORT",
            "PL_DRIVER_LICENSE",
            "PL_NRB",
            "IBAN_CODE",
            "EMAIL_ADDRESS",
            "PHONE_NUMBER",
            "PL_VEHICLE_REGISTRATION",
        ],
        score_threshold=0.5,
    ),
]

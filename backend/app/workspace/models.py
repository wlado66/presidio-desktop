"""Stan pliku roboczego (stan.json). Zawiera dane osobowe – tylko w katalogu roboczym."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.tables.models import TablesState
from app.text.service import Detection


def now() -> datetime:
    return datetime.now(UTC)


class SegmentState(BaseModel):
    id: str
    location: str
    text: str
    detections: list[Detection] = Field(default_factory=list)


class Region(BaseModel):
    """Prostokąt do zaczernienia zaznaczony ręcznie na stronie PDF lub obrazie.

    Współrzędne jako ułamki szerokości i wysokości strony (0–1), niezależne od rozdzielczości
    podglądu. Strona/klatka numerowana od 0.
    """

    page: int = Field(ge=0)
    x0: float = Field(ge=0.0, le=1.0)
    y0: float = Field(ge=0.0, le=1.0)
    x1: float = Field(ge=0.0, le=1.0)
    y1: float = Field(ge=0.0, le=1.0)
    entity_type: str = Field(default="MANUAL_AREA", min_length=1, max_length=64)

    @model_validator(mode="after")
    def _ordered(self) -> Region:
        if self.x1 <= self.x0 or self.y1 <= self.y0:
            raise ValueError("Prostokąt musi mieć dodatnią szerokość i wysokość.")
        return self


ManualAction = Literal[
    "add",
    "add_all",
    "remove",
    "remove_all",
    "change_type",
    "resize",
    "include",
    "exclude",
    "add_area",
    "remove_area",
    "undo",
    "redo",
    "profile_phrase",
]


class ManualChange(BaseModel):
    """Wpis o ręcznej zmianie w przeglądzie (kto, co, kiedy). Bez wartości danych."""

    at: datetime = Field(default_factory=lambda: now())
    user: str
    action: ManualAction
    counts: dict[str, int] = Field(default_factory=dict)  # typ danych → liczba zmian


class MaskedEntry(BaseModel):
    """Zacieniony fragment segmentu: położenie w oryginale i w eksporcie, typy i wartość.

    Wartość jest daną osobową: zapisujemy ją wyłącznie w stan.json pliku roboczego (jak
    tekst segmentów), nigdy w bazie, logach ani eksporcie.
    """

    start: int
    end: int
    masked_start: int
    masked_end: int
    entity_types: list[str]
    value: str


class MaskingMap(BaseModel):
    """Mapowanie eksportu w trybie „Czarne zacienienie” (do odtworzenia z pliku roboczego)."""

    export: str  # nazwa pliku eksportu w katalogu roboczym
    created_at: datetime = Field(default_factory=lambda: now())
    block_length: int | None = None
    segments: dict[str, list[MaskedEntry]] = Field(default_factory=dict)  # id segmentu → wpisy


class ExportInfo(BaseModel):
    filename: str
    created_at: datetime
    saved_to: str | None = None  # pełna ścieżka, gdy zapisano w folderze użytkownika
    original_unchanged: bool
    leaked_values: int  # wartości wykryte, które nadal występują w eksporcie
    note_added: bool = False  # dopisano przypis o wyłączeniu jawności / przypis własny
    note_file: str | None = None  # przypis w osobnym pliku (formaty bez miejsca na przypis)
    # obraz: zaszyfrowane obszary do przywrócenia kluczem (ekran Deanonimizacja)
    key_file: str | None = None
    note_values: int = 0  # zanonimizowane wartości, które występują w treści przypisu
    # sposób anonimizacji: etykiety (operatory profilu) albo czarne zacienienie
    style: Literal["labels", "blackout"] = "labels"


ItemStatus = Literal["new", "analyzing", "review", "error"]


class WorkItem(BaseModel):
    id: str
    owner: str
    filename: str
    extension: str
    size: int
    sha256: str
    source_path: str | None = None  # tylko tryb stanowiskowy: oryginał na dysku użytkownika
    created_at: datetime = Field(default_factory=now)
    updated_at: datetime = Field(default_factory=now)
    status: ItemStatus = "new"
    error: str | None = None
    profile_id: int | None = None
    segments: list[SegmentState] = Field(default_factory=list)
    exports: list[ExportInfo] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    tables: TablesState | None = None  # ekran „Dane tabelaryczne”
    regions: list[Region] = Field(default_factory=list)  # ręczne prostokąty (PDF, obrazy)
    manual_log: list[ManualChange] = Field(default_factory=list)
    masking_maps: list[MaskingMap] = Field(default_factory=list)  # eksporty z zacienieniem


class WorkItemSummary(BaseModel):
    id: str
    filename: str
    size: int
    sha256: str
    source_path: str | None
    created_at: datetime
    updated_at: datetime
    status: ItemStatus
    error: str | None
    profile_id: int | None
    detections: int
    exports: list[ExportInfo]
    warnings: list[str]
    expires_at: datetime

    @classmethod
    def of(cls, item: WorkItem, expires_at: datetime) -> WorkItemSummary:
        return cls(
            id=item.id,
            filename=item.filename,
            size=item.size,
            sha256=item.sha256,
            source_path=item.source_path,
            created_at=item.created_at,
            updated_at=item.updated_at,
            status=item.status,
            error=item.error,
            profile_id=item.profile_id,
            detections=sum(1 for s in item.segments for d in s.detections if not d.excluded),
            exports=item.exports,
            warnings=item.warnings,
            expires_at=expires_at,
        )

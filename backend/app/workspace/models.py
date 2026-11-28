"""Stan pliku roboczego (stan.json). Zawiera dane osobowe – tylko w katalogu roboczym."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.text.service import Detection


def now() -> datetime:
    return datetime.now(UTC)


class SegmentState(BaseModel):
    id: str
    location: str
    text: str
    detections: list[Detection] = Field(default_factory=list)


class ExportInfo(BaseModel):
    filename: str
    created_at: datetime
    saved_to: str | None = None  # pełna ścieżka, gdy zapisano w folderze użytkownika
    original_unchanged: bool
    leaked_values: int  # wartości wykryte, które nadal występują w eksporcie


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
            detections=sum(len(s.detections) for s in item.segments),
            exports=item.exports,
            expires_at=expires_at,
        )

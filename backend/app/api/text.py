"""Analiza i anonimizacja tekstu."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from presidio_analyzer import AnalyzerEngine
from presidio_anonymizer import AnonymizerEngine
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from app.api.deps import get_engines, get_owner, get_session
from app.audit import service as audit
from app.profiles import service as profiles
from app.profiles.schemas import ProfileData
from app.recognizers import custom as recognizer_settings
from app.text import service
from app.text.service import AnonymizeResult, Detection
from app.workspace.models import ManualAction

router = APIRouter(prefix="/api", tags=["text"])
SessionDep = Annotated[Session, Depends(get_session)]
EnginesDep = Annotated[tuple[AnalyzerEngine, AnonymizerEngine], Depends(get_engines)]

MAX_TEXT = 500_000


class _ProfileRef(BaseModel):
    profile_id: int | None = None
    profile: ProfileData | None = None

    @model_validator(mode="after")
    def _one_profile(self) -> "_ProfileRef":
        if (self.profile_id is None) == (self.profile is None):
            raise ValueError("Podaj profile_id albo profile.")
        return self

    def resolve(self, session: Session) -> ProfileData:
        if self.profile is not None:
            return self.profile
        assert self.profile_id is not None
        try:
            row = profiles.get_profile(session, self.profile_id)
        except profiles.ProfileError as exc:
            raise HTTPException(exc.status, detail=str(exc)) from exc
        return ProfileData.model_validate(row.data)


class AnalyzeRequest(_ProfileRef):
    text: str = Field(max_length=MAX_TEXT)


class AnalyzeResponse(BaseModel):
    detections: list[Detection]


class AnonymizeRequest(_ProfileRef):
    text: str = Field(max_length=MAX_TEXT)
    detections: list[Detection]
    encryption_key: str | None = None


@router.get("/entities", response_model=list[str])
def supported_entities(
    engines: EnginesDep, language: Annotated[str, Query(pattern="^(pl|en)$")] = "pl"
) -> list[str]:
    """Typy danych silnika i włączonych rozpoznawaczy własnych (ekran Rozpoznawacze)."""
    analyzer, _ = engines
    types = set(analyzer.get_supported_entities(language=language))
    types.update(recognizer_settings.current().custom_entities(language))
    return sorted(types)


@router.post("/text/analyze", response_model=AnalyzeResponse)
def analyze_text(req: AnalyzeRequest, engines: EnginesDep, session: SessionDep) -> AnalyzeResponse:
    analyzer, _ = engines
    profile = req.resolve(session)
    return AnalyzeResponse(detections=service.analyze(analyzer, req.text, profile))


@router.post("/text/anonymize", response_model=AnonymizeResult)
def anonymize_text(
    req: AnonymizeRequest,
    engines: EnginesDep,
    session: SessionDep,
    request: Request,
    owner: Annotated[str, Depends(get_owner)],
) -> AnonymizeResult:
    _, anonymizer = engines
    profile = req.resolve(session)
    try:
        result = service.anonymize(
            anonymizer, req.text, req.detections, profile, req.encryption_key
        )
    except ValueError as exc:
        raise HTTPException(422, detail=str(exc)) from exc
    counts = audit.count_types(d.entity_type for d in service.active(req.detections))
    audit.record(request.app.state.db.sessionmaker, owner, "anonymize_text", None, counts)
    return result


class ManualLogRequest(BaseModel):
    """Ręczna zmiana na ekranie Tekst (stan tylko w przeglądarce): wpis do dziennika."""

    action: ManualAction
    entity_types: list[str] = Field(default_factory=list, max_length=10_000)


@router.post("/text/manual", status_code=204)
def log_manual_change(
    req: ManualLogRequest, request: Request, owner: Annotated[str, Depends(get_owner)]
) -> None:
    """Kto, co, kiedy i ile wykryć wg typu; bez treści tekstu."""
    counts = audit.count_types(e[:64] for e in req.entity_types)
    audit.record(request.app.state.db.sessionmaker, owner, f"manual_{req.action}", None, counts)

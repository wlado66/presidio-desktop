"""Ekran Rozpoznawacze: wbudowane (włącz/wyłącz), własne (wzorce, lista słów, kontekst),
test na żywo. Zmiany dotyczą całej aplikacji, w trybie serwerowym tylko administrator."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from presidio_analyzer import AnalyzerEngine, EntityRecognizer, PatternRecognizer
from presidio_anonymizer import AnonymizerEngine
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_engines, get_owner, get_session, require_admin
from app.audit import service as audit
from app.recognizers import custom
from app.recognizers.custom import CustomRecognizerData, CustomRecognizerOut, RecognizerError
from app.text.service import Detection, _to_detection, recognizer_name

router = APIRouter(prefix="/api/recognizers", tags=["recognizers"])
SessionDep = Annotated[Session, Depends(get_session)]
EnginesDep = Annotated[tuple[AnalyzerEngine, AnonymizerEngine], Depends(get_engines)]

MAX_TEST_TEXT = 20_000
TEST_NAME = "__test__"


class BuiltinRecognizer(BaseModel):
    name: str
    entities: list[str]
    languages: list[str]
    kind: Literal["pattern", "ner", "other"]
    context: list[str]
    enabled: bool


class RecognizersOut(BaseModel):
    builtin: list[BuiltinRecognizer]
    custom: list[CustomRecognizerOut]


class EnabledUpdate(BaseModel):
    enabled: bool


class TestRequest(BaseModel):
    recognizer: CustomRecognizerData
    text: str = Field(max_length=MAX_TEST_TEXT)


class TestResponse(BaseModel):
    detections: list[Detection]


# Rozpoznawacze oparte na modelu językowym (NER) w Presidio.
NER_CLASSES = ("spacy", "transformers", "gliner", "stanza", "flair")


def _kind(recognizer: EntityRecognizer) -> Literal["pattern", "ner", "other"]:
    """Wzorzec, model językowy albo inny algorytm (np. numery telefonów: phonenumbers)."""
    if isinstance(recognizer, PatternRecognizer):
        return "pattern"
    cls = type(recognizer).__name__.lower()
    if any(cls.startswith(n) for n in NER_CLASSES):
        return "ner"
    return "other"


def _builtin(analyzer: AnalyzerEngine, languages: list[str]) -> dict[str, BuiltinRecognizer]:
    """Rozpoznawacze z rejestru silnika (jedna pozycja na nazwę, z listą języków)."""
    disabled = custom.current().disabled
    out: dict[str, BuiltinRecognizer] = {}
    for r in analyzer.registry.recognizers:
        if r.supported_language not in languages:
            continue
        name: str = getattr(r, "name", type(r).__name__)
        item = out.get(name)
        if item is None:
            item = out[name] = BuiltinRecognizer(
                name=name,
                entities=[],
                languages=[],
                kind=_kind(r),
                context=[],
                enabled=name not in disabled,
            )
        item.entities = sorted({*item.entities, *r.supported_entities})
        item.languages = sorted({*item.languages, r.supported_language})
        item.context = sorted({*item.context, *(r.context or [])})
    return out


def _error(exc: RecognizerError) -> HTTPException:
    return HTTPException(exc.status, detail=str(exc))


@router.get("", response_model=RecognizersOut)
def list_recognizers(request: Request, engines: EnginesDep, session: SessionDep) -> RecognizersOut:
    analyzer, _ = engines
    builtin = _builtin(analyzer, request.app.state.settings.languages)
    return RecognizersOut(
        builtin=sorted(builtin.values(), key=lambda b: b.name.lower()),
        custom=custom.list_custom(session),
    )


@router.put(
    "/builtin/{name}",
    response_model=BuiltinRecognizer,
    dependencies=[Depends(require_admin)],
)
def set_builtin(
    name: str, body: EnabledUpdate, request: Request, engines: EnginesDep, session: SessionDep
) -> BuiltinRecognizer:
    analyzer, _ = engines
    builtin = _builtin(analyzer, request.app.state.settings.languages)
    if name not in builtin:
        raise HTTPException(404, detail="Nie ma takiego rozpoznawacza wbudowanego.")
    custom.set_enabled(session, name, body.enabled)
    audit.record(
        request.app.state.db.sessionmaker,
        get_owner(request),
        "recognizer_enable" if body.enabled else "recognizer_disable",
    )
    return builtin[name].model_copy(update={"enabled": body.enabled})


def _builtin_names(request: Request, analyzer: AnalyzerEngine) -> set[str]:
    return set(_builtin(analyzer, request.app.state.settings.languages)) | {TEST_NAME}


@router.post(
    "/custom",
    response_model=CustomRecognizerOut,
    status_code=201,
    dependencies=[Depends(require_admin)],
)
def create_custom(
    body: CustomRecognizerData, request: Request, engines: EnginesDep, session: SessionDep
) -> CustomRecognizerOut:
    try:
        out = custom.create(session, body, _builtin_names(request, engines[0]))
    except RecognizerError as exc:
        raise _error(exc) from exc
    audit.record(request.app.state.db.sessionmaker, get_owner(request), "recognizer_create")
    return out


@router.put(
    "/custom/{rec_id}",
    response_model=CustomRecognizerOut,
    dependencies=[Depends(require_admin)],
)
def update_custom(
    rec_id: int,
    body: CustomRecognizerData,
    request: Request,
    engines: EnginesDep,
    session: SessionDep,
) -> CustomRecognizerOut:
    try:
        out = custom.update(session, rec_id, body, _builtin_names(request, engines[0]))
    except RecognizerError as exc:
        raise _error(exc) from exc
    audit.record(request.app.state.db.sessionmaker, get_owner(request), "recognizer_update")
    return out


@router.delete("/custom/{rec_id}", status_code=204, dependencies=[Depends(require_admin)])
def delete_custom(rec_id: int, request: Request, session: SessionDep) -> None:
    try:
        custom.delete(session, rec_id)
    except RecognizerError as exc:
        raise _error(exc) from exc
    audit.record(request.app.state.db.sessionmaker, get_owner(request), "recognizer_delete")


@router.post("/test", response_model=TestResponse)
def test_recognizer(body: TestRequest, engines: EnginesDep) -> TestResponse:
    """Test definicji na przykładowym tekście bez zapisu: tylko wyniki tego rozpoznawacza
    (z kontekstem), bez progu pewności. Tekst nie jest nigdzie zapisywany."""
    analyzer, _ = engines
    data = body.recognizer
    try:
        custom.check_safe(data)  # test jest dostępny dla każdego użytkownika (ReDoS)
    except RecognizerError as exc:
        raise _error(exc) from exc
    results = analyzer.analyze(
        text=body.text,
        language=data.language,
        entities=[data.entity_type],
        ad_hoc_recognizers=[custom.build(data, name=TEST_NAME)],
        score_threshold=0.0,
        return_decision_process=True,
    )
    mine = sorted(
        (r for r in results if recognizer_name(r) == TEST_NAME), key=lambda r: (r.start, -r.end)
    )
    detections = [_to_detection(r, body.text) for r in mine]
    for d in detections:
        if d.explanation is not None:
            d.explanation.recognizer = data.name
    return TestResponse(detections=detections)

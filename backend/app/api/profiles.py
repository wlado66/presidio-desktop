"""Profile anonimizacji: lista, edycja, import i eksport YAML."""

from typing import Annotated, Literal

from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_owner, get_session, require_admin
from app.audit import service as audit
from app.profiles import service
from app.profiles.schemas import ProfileData, ProfileOut

router = APIRouter(prefix="/api/profiles", tags=["profiles"])
SessionDep = Annotated[Session, Depends(get_session)]


def _handle(exc: service.ProfileError) -> HTTPException:
    return HTTPException(exc.status, detail=str(exc))


@router.get("", response_model=list[ProfileOut])
def list_profiles(session: SessionDep) -> list[ProfileOut]:
    return service.list_profiles(session)


@router.post("", response_model=ProfileOut, status_code=201, dependencies=[Depends(require_admin)])
def create_profile(data: ProfileData, session: SessionDep) -> ProfileOut:
    try:
        return service.create_profile(session, data)
    except service.ProfileError as exc:
        raise _handle(exc) from exc


@router.get("/{profile_id}", response_model=ProfileOut)
def get_profile(profile_id: int, session: SessionDep) -> ProfileOut:
    try:
        return service.to_out(service.get_profile(session, profile_id))
    except service.ProfileError as exc:
        raise _handle(exc) from exc


@router.put("/{profile_id}", response_model=ProfileOut, dependencies=[Depends(require_admin)])
def update_profile(profile_id: int, data: ProfileData, session: SessionDep) -> ProfileOut:
    try:
        return service.update_profile(session, profile_id, data)
    except service.ProfileError as exc:
        raise _handle(exc) from exc


class PhraseRequest(BaseModel):
    """„Dodaj do profilu” z menu podręcznego: fraza do ignorowania albo zawsze do anonimizacji."""

    list: Literal["allow", "deny"]
    phrase: str = Field(min_length=1, max_length=500)


@router.post(
    "/{profile_id}/phrases", response_model=ProfileOut, dependencies=[Depends(require_admin)]
)
def add_phrase(
    profile_id: int,
    req: PhraseRequest,
    session: SessionDep,
    request: Request,
    owner: Annotated[str, Depends(get_owner)],
) -> ProfileOut:
    try:
        profile, added = service.add_phrase(session, profile_id, req.list, req.phrase)
    except service.ProfileError as exc:
        raise _handle(exc) from exc
    if added:  # w dzienniku tylko rodzaj listy, bez treści frazy
        kind = "ALLOW_LIST" if req.list == "allow" else "DENY_LIST"
        audit.record(
            request.app.state.db.sessionmaker, owner, "manual_profile_phrase", None, {kind: 1}
        )
    return profile


@router.delete("/{profile_id}", status_code=204, dependencies=[Depends(require_admin)])
def delete_profile(profile_id: int, session: SessionDep) -> Response:
    try:
        service.delete_profile(session, profile_id)
    except service.ProfileError as exc:
        raise _handle(exc) from exc
    return Response(status_code=204)


@router.get("/{profile_id}/export")
def export_profile(profile_id: int, session: SessionDep) -> Response:
    try:
        row = service.get_profile(session, profile_id)
    except service.ProfileError as exc:
        raise _handle(exc) from exc
    return Response(
        service.export_yaml(row),
        media_type="application/x-yaml",
        headers={"Content-Disposition": f'attachment; filename="profil-{row.id}.yaml"'},
    )


@router.post(
    "/import", response_model=ProfileOut, status_code=201, dependencies=[Depends(require_admin)]
)
def import_profile(
    session: SessionDep, text: Annotated[str, Body(media_type="text/plain")]
) -> ProfileOut:
    try:
        return service.import_yaml(session, text)
    except service.ProfileError as exc:
        raise _handle(exc) from exc
    except ValueError as exc:  # błędy walidacji pydantic
        raise HTTPException(422, detail=str(exc)) from exc

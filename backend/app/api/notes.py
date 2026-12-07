"""Przypisy: domyślne ustawienia przypisu użytkownika i zapisane przypisy własne."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_owner, get_session, get_user, require_admin
from app.db.models import SavedFootnote, UserPreference
from app.documents.footnote import NoteError, NoteOptions, render_note
from app.workspace.masking import MaskingOptions

router = APIRouter(prefix="/api", tags=["notes"])
SessionDep = Annotated[Session, Depends(get_session)]
OwnerDep = Annotated[str, Depends(get_owner)]
NOTE_KEY = "note"
MASKING_KEY = "masking"


class FootnoteIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    text: str = Field(min_length=1, max_length=4000)


class FootnoteOut(FootnoteIn):
    id: int


class NotePreview(BaseModel):
    lines: list[str]


@router.get("/preferences/note", response_model=NoteOptions)
def get_note_preferences(session: SessionDep, owner: OwnerDep, request: Request) -> NoteOptions:
    pref = session.get(UserPreference, (owner, NOTE_KEY))
    if pref:
        return NoteOptions.model_validate(pref.value)
    # Tryb serwerowy: imię i nazwisko z Active Directory jako wartość domyślna.
    user = get_user(request)
    return NoteOptions(person=user.display_name if user.login != "local" else "")


@router.put("/preferences/note", response_model=NoteOptions)
def put_note_preferences(opts: NoteOptions, session: SessionDep, owner: OwnerDep) -> NoteOptions:
    pref = session.get(UserPreference, (owner, NOTE_KEY))
    if pref is None:
        session.add(UserPreference(owner=owner, key=NOTE_KEY, value=opts.model_dump()))
    else:
        pref.value = opts.model_dump()
    session.commit()
    return opts


@router.get("/preferences/masking", response_model=MaskingOptions)
def get_masking_preferences(session: SessionDep, owner: OwnerDep) -> MaskingOptions:
    """Sposób anonimizacji przy eksporcie (domyślnie etykiety) i długość zacienienia."""
    pref = session.get(UserPreference, (owner, MASKING_KEY))
    return MaskingOptions.model_validate(pref.value) if pref else MaskingOptions()


@router.put("/preferences/masking", response_model=MaskingOptions)
def put_masking_preferences(
    opts: MaskingOptions, session: SessionDep, owner: OwnerDep
) -> MaskingOptions:
    pref = session.get(UserPreference, (owner, MASKING_KEY))
    if pref is None:
        session.add(UserPreference(owner=owner, key=MASKING_KEY, value=opts.model_dump()))
    else:
        pref.value = opts.model_dump()
    session.commit()
    return opts


@router.post("/notes/preview", response_model=NotePreview)
def preview_note(opts: NoteOptions) -> NotePreview:
    try:
        return NotePreview(lines=render_note(opts))
    except NoteError as exc:
        raise HTTPException(422, detail=str(exc)) from exc


@router.get("/footnotes", response_model=list[FootnoteOut])
def list_footnotes(session: SessionDep) -> list[FootnoteOut]:
    rows = session.scalars(select(SavedFootnote).order_by(SavedFootnote.name)).all()
    return [FootnoteOut(id=r.id, name=r.name, text=r.text) for r in rows]


@router.post("/footnotes", response_model=FootnoteOut, status_code=201)
def create_footnote(data: FootnoteIn, session: SessionDep) -> FootnoteOut:
    row = SavedFootnote(name=data.name.strip(), text=data.text.strip())
    session.add(row)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(409, detail="Przypis o tej nazwie już istnieje.") from exc
    return FootnoteOut(id=row.id, name=row.name, text=row.text)


@router.delete("/footnotes/{footnote_id}", status_code=204, dependencies=[Depends(require_admin)])
def delete_footnote(footnote_id: int, session: SessionDep) -> None:
    row = session.get(SavedFootnote, footnote_id)
    if row is None:
        raise HTTPException(404, detail="Nie znaleziono przypisu.")
    session.delete(row)
    session.commit()

"""Aktualizacje: stan, ustawienie „Sprawdzaj aktualizacje”, ręczne sprawdzenie, pobranie.

Wszystko tylko dla administratora: na stanowisku jest nim użytkownik lokalny, w trybie
serwerowym grupa Presidio-Admins (inni użytkownicy nie widzą komunikatu o aktualizacji).
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_session, require_admin
from app.db.models import UserPreference
from app.updates.service import UpdateError, Updater, UpdateStatus

router = APIRouter(prefix="/api/updates", tags=["updates"], dependencies=[Depends(require_admin)])

# Ustawienie całej instalacji (nie użytkownika). „*” nie występuje w loginach AD.
SYSTEM_OWNER = "*system*"
PREF_KEY = "update_check"

SessionDep = Annotated[Session, Depends(get_session)]


class UpdateSettings(BaseModel):
    enabled: bool


def _updater(request: Request) -> Updater:
    updater: Updater = request.app.state.updater
    return updater


def load_preference(session: Session) -> bool:
    pref = session.get(UserPreference, (SYSTEM_OWNER, PREF_KEY))
    return bool(pref.value.get("enabled", True)) if pref else True


@router.get("", response_model=UpdateStatus)
def update_status(request: Request) -> UpdateStatus:
    return _updater(request).status()


@router.put("/settings", response_model=UpdateStatus)
def update_settings(req: UpdateSettings, request: Request, session: SessionDep) -> UpdateStatus:
    updater = _updater(request)
    if not updater.policy_enabled and req.enabled:
        raise HTTPException(
            409, detail="Sprawdzanie aktualizacji wyłączył administrator w konfiguracji instalacji."
        )
    pref = session.get(UserPreference, (SYSTEM_OWNER, PREF_KEY))
    if pref is None:
        session.add(
            UserPreference(owner=SYSTEM_OWNER, key=PREF_KEY, value={"enabled": req.enabled})
        )
    else:
        pref.value = {"enabled": req.enabled}
    session.commit()
    updater.user_enabled = req.enabled
    if req.enabled:
        updater.check_in_background()
    return updater.status()


@router.post("/check", response_model=UpdateStatus)
def check_now(request: Request) -> UpdateStatus:
    """Ręczne sprawdzenie (przycisk „Sprawdź aktualizacje”). Błąd sieci nie jest błędem API."""
    return _updater(request).check()


@router.post("/download", response_model=UpdateStatus)
def download(request: Request) -> UpdateStatus:
    updater = _updater(request)
    try:
        updater.start_download()
    except UpdateError as exc:
        raise HTTPException(409, detail=str(exc)) from exc
    return updater.status()

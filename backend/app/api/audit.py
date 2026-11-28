"""Dziennik audytu i statystyki (administrator)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_session, require_admin
from app.audit import service
from app.audit.service import AuditPage, AuditStats

router = APIRouter(prefix="/api/audit", tags=["audit"], dependencies=[Depends(require_admin)])


@router.get("", response_model=AuditPage)
def audit_log(
    session: Annotated[Session, Depends(get_session)],
    user: str | None = None,
    operation: str | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AuditPage:
    return service.query(session, user, operation, limit, offset)


@router.get("/stats", response_model=AuditStats)
def audit_stats(
    session: Annotated[Session, Depends(get_session)],
    days: Annotated[int, Query(ge=1, le=365)] = 30,
) -> AuditStats:
    return service.stats(session, days)

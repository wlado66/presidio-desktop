"""Dziennik audytu: użytkownik, czas, nazwa pliku, operacja, liczby wykryć wg typu. Bez wartości."""

from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from typing import get_args

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import AuditEntry
from app.workspace.models import ManualAction

logger = logging.getLogger(__name__)

OPERATIONS = (
    "login",
    "logout",
    "anonymize_text",
    "analyze_document",
    "export_document",
    "batch",
    "analyze_table",
    "export_table",
    "deanonymize",
    # ręczne zmiany w przeglądzie (Tekst, Dokumenty, Dane tabelaryczne): manual_<akcja>
    *(f"manual_{a}" for a in get_args(ManualAction)),
)


class AuditOut(BaseModel):
    id: int
    at: datetime
    user: str
    operation: str
    filename: str | None
    counts: dict[str, int]
    success: bool
    mode: str | None = None  # eksport: sposób anonimizacji (labels/blackout)


class AuditPage(BaseModel):
    total: int
    entries: list[AuditOut]


class AuditStats(BaseModel):
    days: int
    operations: dict[str, int]
    entities: dict[str, int]
    users: dict[str, int]


def count_types(entity_types: Iterable[str]) -> dict[str, int]:
    return dict(Counter(entity_types))


def record(
    sm: sessionmaker[Session],
    user: str,
    operation: str,
    filename: str | None = None,
    counts: dict[str, int] | None = None,
    success: bool = True,
    *,
    mode: str | None = None,
) -> None:
    """Zapis wpisu. Błąd zapisu nie przerywa operacji użytkownika, ale trafia do logu."""
    try:
        with sm() as session:
            session.add(
                AuditEntry(
                    user=user,
                    operation=operation,
                    filename=filename,
                    counts=counts or {},
                    success=success,
                    mode=mode,
                )
            )
            session.commit()
    except Exception:
        logger.exception("Nie udało się zapisać wpisu dziennika audytu (%s)", operation)


def _out(e: AuditEntry) -> AuditOut:
    return AuditOut(
        id=e.id,
        at=e.at,
        user=e.user,
        operation=e.operation,
        filename=e.filename,
        counts=e.counts,
        success=e.success,
        mode=e.mode,
    )


def query(
    session: Session,
    user: str | None = None,
    operation: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> AuditPage:
    stmt = select(AuditEntry)
    if user:
        stmt = stmt.where(AuditEntry.user == user)
    if operation:
        stmt = stmt.where(AuditEntry.operation == operation)
    total = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = session.scalars(
        stmt.order_by(AuditEntry.at.desc(), AuditEntry.id.desc()).limit(limit).offset(offset)
    ).all()
    return AuditPage(total=total, entries=[_out(r) for r in rows])


def stats(session: Session, days: int = 30) -> AuditStats:
    since = datetime.now(UTC) - timedelta(days=days)
    rows = session.scalars(select(AuditEntry).where(AuditEntry.at >= since)).all()
    operations: Counter[str] = Counter()
    entities: Counter[str] = Counter()
    users: Counter[str] = Counter()
    for r in rows:
        operations[r.operation] += 1
        users[r.user] += 1
        if r.operation in ("export_document", "export_table", "anonymize_text", "batch"):
            entities.update(r.counts)
    return AuditStats(
        days=days, operations=dict(operations), entities=dict(entities), users=dict(users)
    )

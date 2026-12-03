"""Kolejka zadań w tle ze stanem w SQLite.

Tryb stanowiskowy: wątki w procesie aplikacji, korzystające z już załadowanego silnika
(drugi proces z modelami podwoiłby zużycie pamięci). Tryb serwerowy (etap 6) doda
procesy robocze; interfejs JobQueue zostaje ten sam.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel
from sqlalchemy.orm import sessionmaker

from app.core.safe_errors import public_message
from app.db.models import Job

logger = logging.getLogger(__name__)

JobStatus = Literal["queued", "running", "done", "error"]


class JobOut(BaseModel):
    id: str
    kind: str
    status: JobStatus
    ref: str | None
    progress: int
    total: int
    message: str | None
    result: dict[str, Any] | None
    created_at: datetime
    finished_at: datetime | None


class JobContext:
    """Przekazywany do zadania: raportowanie postępu."""

    def __init__(self, queue: JobQueue, job_id: str) -> None:
        self._queue = queue
        self.job_id = job_id

    def progress(self, done: int, total: int) -> None:
        self._queue._update(self.job_id, progress=done, total=total)


class JobQueue:
    def __init__(self, sm: sessionmaker[Any], workers: int = 2) -> None:
        self._sm = sm
        self._executor = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="job")

    def submit(
        self,
        owner: str,
        kind: str,
        func: Callable[[JobContext], dict[str, Any] | None],
        ref: str | None = None,
    ) -> JobOut:
        job_id = uuid.uuid4().hex
        with self._sm() as s:
            s.add(Job(id=job_id, owner=owner, kind=kind, status="queued", ref=ref))
            s.commit()
        self._executor.submit(self._run, job_id, func)
        return self.get(job_id, owner)

    def _run(self, job_id: str, func: Callable[[JobContext], dict[str, Any] | None]) -> None:
        self._update(job_id, status="running")
        try:
            result = func(JobContext(self, job_id))
        except Exception as exc:  # noqa: BLE001 – błąd zapisujemy w zadaniu
            logger.exception("Zadanie %s zakończone błędem", job_id)
            self._update(
                job_id,
                status="error",
                message=public_message(exc),  # baza: bez treści dokumentów
                finished_at=datetime.now(UTC),
            )
            return
        self._update(job_id, status="done", result=result, finished_at=datetime.now(UTC))

    def _update(self, job_id: str, **fields: Any) -> None:
        with self._sm() as s:
            job = s.get(Job, job_id)
            if job is None:
                return
            for key, value in fields.items():
                setattr(job, key, value)
            s.commit()

    def get(self, job_id: str, owner: str) -> JobOut:
        with self._sm() as s:
            job = s.get(Job, job_id)
            if job is None or job.owner != owner:
                raise KeyError(job_id)
            return JobOut.model_validate(job, from_attributes=True)

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)

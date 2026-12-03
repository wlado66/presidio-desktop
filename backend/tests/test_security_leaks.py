"""Dane osobowe nie trafiają do dziennika technicznego, bazy SQLite ani raportów.

Pliki robocze (``<data_dir>/robocze``) zawierają dane z założenia (kopia oryginału, stan
przeglądu) i podlegają retencji; wszystko poza nimi musi być wolne od wartości z dokumentów.
"""

import csv
import io
import logging
import time
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from tests_helpers import make_contract

from app.core import safe_errors
from app.core.safe_errors import OMITTED, public_message
from app.documents.base import UnsupportedFormatError
from app.text import service as text_service

PESEL = "44051401359"
EMAIL = "jan.kowalski@example.com"
NIP = "123-456-32-18"
VALUES = [PESEL, EMAIL, NIP, "Kowalski"]


@pytest.fixture
def log_file(tmp_path: Path):  # type: ignore[no-untyped-def]
    """Dziennik jak w aplikacji (plik), na poziomie DEBUG dla wszystkich bibliotek."""
    path = tmp_path / "dziennik.log"
    handler = logging.FileHandler(path, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    old_level = root.level
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)
    yield path
    root.removeHandler(handler)
    root.setLevel(old_level)
    handler.close()


def _persistent_text(data_dir: Path) -> str:
    """Wszystko, co aplikacja zapisała poza plikami roboczymi (baza, WAL, dzienniki…)."""
    workspace = data_dir / "robocze"
    chunks = []
    for path in data_dir.rglob("*"):
        if path.is_file() and workspace not in path.parents:
            chunks.append(path.read_bytes().decode("utf-8", errors="replace"))
    return "\n".join(chunks)


def _assert_clean(text: str, where: str) -> None:
    for value in VALUES:
        assert value not in text, f"{value!r} w: {where}"


def _wait(client: TestClient, job: dict) -> dict:  # type: ignore[type-arg]
    for _ in range(1000):
        job = client.get(f"/api/jobs/{job['id']}").json()
        if job["status"] in ("done", "error"):
            return job
        time.sleep(0.01)
    raise AssertionError("zadanie nie skończyło się")


def test_full_flow_leaves_no_personal_data_outside_workspace(
    ready_client: TestClient, tmp_path: Path, log_file: Path
) -> None:
    src = make_contract(tmp_path / "umowa.docx")
    profile_id = ready_client.get("/api/profiles").json()[0]["id"]

    # Tekst
    resp = ready_client.post(
        "/api/text/analyze", json={"text": f"PESEL {PESEL}, {EMAIL}", "profile_id": profile_id}
    )
    assert resp.status_code == 200 and resp.json()["detections"]

    # Dokument: wczytanie, analiza, przegląd, eksport
    item = ready_client.post(
        "/api/documents/upload", files={"files": (src.name, src.read_bytes())}
    ).json()[0]
    job = ready_client.post(f"/api/documents/{item['id']}/analyze", json={"profile_id": profile_id})
    assert _wait(ready_client, job.json())["status"] == "done"
    export = ready_client.post(f"/api/documents/{item['id']}/export", json={})
    assert export.status_code == 200, export.text

    # Wsadowo: raport CSV obok wyników
    batch = ready_client.post(
        "/api/batch", json={"profile_id": profile_id, "item_ids": [item["id"]]}
    )
    result = _wait(ready_client, batch.json())
    assert result["status"] == "done", result
    download = ready_client.get(f"/api/batch/{result['result']['batch']}/download")
    with zipfile.ZipFile(io.BytesIO(download.content)) as zf:
        reports = [n for n in zf.namelist() if n.endswith(".csv")]
        assert reports
        for name in reports:
            report = zf.read(name).decode("utf-8-sig")
            _assert_clean(report, f"raport {name}")
            assert list(csv.reader(io.StringIO(report)))

    ready_client.get("/api/audit")  # dziennik audytu: tylko liczby wykryć
    _assert_clean(log_file.read_text(encoding="utf-8"), "dziennik techniczny")
    _assert_clean(_persistent_text(tmp_path), "baza i pliki poza katalogiem roboczym")


def test_failed_job_with_personal_data_in_exception(
    ready_client: TestClient, tmp_path: Path, log_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Wyjątek biblioteki z fragmentem dokumentu w komunikacie: w odpowiedzi zadania (tabela
    jobs) i w dzienniku zostaje tylko typ błędu."""

    def boom(*_a: object, **_k: object) -> None:
        raise ValueError(f"nie można przetworzyć 'PESEL {PESEL}, {EMAIL}'")

    monkeypatch.setattr(text_service, "analyze", boom)
    src = make_contract(tmp_path / "umowa.docx")
    item = ready_client.post(
        "/api/documents/upload", files={"files": (src.name, src.read_bytes())}
    ).json()[0]
    profile_id = ready_client.get("/api/profiles").json()[0]["id"]
    job = ready_client.post(f"/api/documents/{item['id']}/analyze", json={"profile_id": profile_id})
    done = _wait(ready_client, job.json())
    assert done["status"] == "error"
    assert "ValueError" in done["message"]
    _assert_clean(done["message"], "komunikat zadania")
    log = log_file.read_text(encoding="utf-8")
    assert "Traceback" in log and "ValueError" in log and OMITTED in log
    _assert_clean(log, "dziennik techniczny")
    _assert_clean(_persistent_text(tmp_path), "baza")


def test_safe_traceback_keeps_frames_and_chain_without_messages() -> None:
    def inner() -> None:
        raise KeyError(PESEL)

    def outer() -> None:
        try:
            inner()
        except KeyError as exc:
            raise RuntimeError(f"wartość {EMAIL}") from exc

    logger = logging.getLogger("test.bezpieczny")
    safe_errors.install()
    record = None
    try:
        outer()
    except RuntimeError:
        record = logger.makeRecord(
            logger.name, logging.ERROR, __file__, 1, "błąd", (), __import__("sys").exc_info()
        )
    assert record is not None
    text = logging.Formatter().format(record)
    assert "inner" in text and "outer" in text  # ramki zostają
    assert "builtins.KeyError" in text and "builtins.RuntimeError" in text
    assert PESEL not in text and EMAIL not in text


def test_install_is_idempotent() -> None:
    safe_errors.install()
    factory = logging.getLogRecordFactory()
    safe_errors.install()
    assert logging.getLogRecordFactory() is factory


def test_public_message() -> None:
    assert (
        public_message(UnsupportedFormatError("Nieobsługiwany format.")) == "Nieobsługiwany format."
    )
    assert PESEL not in public_message(ValueError(PESEL))
    assert "ValueError" in public_message(ValueError(PESEL))
    assert public_message(zipfile.BadZipFile("File is not a zip file")) == "File is not a zip file"

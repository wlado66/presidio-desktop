"""Przegląd wykryć: odznaczone wykrycia nie trafiają do eksportu, wybór jest zapamiętany."""

import time
import zipfile
from pathlib import Path

import openpyxl
import pytest
from fastapi.testclient import TestClient
from test_pdf_images import make_scan_pdf, make_text_pdf, needs_ocr
from tests_helpers import make_contract

from app.documents.registry import handler_for
from app.workspace.files import sha256_of

PESEL = "44051401359"
EMAIL = "jan.kowalski@example.com"


def _wait_job(client: TestClient, job: dict) -> dict:  # type: ignore[type-arg]
    for _ in range(1000):
        job = client.get(f"/api/jobs/{job['id']}").json()
        if job["status"] in ("done", "error"):
            return job
        time.sleep(0.01)
    raise AssertionError("zadanie nie skończyło się")


def _analyzed(client: TestClient, path: Path) -> dict:  # type: ignore[type-arg]
    resp = client.post("/api/documents/upload", files={"files": (path.name, path.read_bytes())})
    assert resp.status_code == 201, resp.text
    item_id = resp.json()[0]["id"]
    pid = client.get("/api/profiles").json()[0]["id"]
    job = client.post(f"/api/documents/{item_id}/analyze", json={"profile_id": pid}).json()
    assert _wait_job(client, job)["status"] == "done"
    full = client.get(f"/api/documents/{item_id}").json()
    assert full["status"] == "review"
    return full


def _detections(item: dict, entity: str) -> list[dict]:  # type: ignore[type-arg]
    return [d for s in item["segments"] for d in s["detections"] if d["entity_type"] == entity]


def _export_text(client: TestClient, item_id: str, tmp_path: Path, **body: object) -> str:
    resp = client.post(f"/api/documents/{item_id}/export", json=body)
    assert resp.status_code == 200, resp.text
    info = resp.json()
    assert info["export"]["original_unchanged"] is True
    out = tmp_path / "wynik" / info["export"]["filename"]
    out.parent.mkdir(exist_ok=True)
    out.write_bytes(client.get(info["download_url"]).content)
    handler = handler_for(out)
    # all_text: warstwa tekstu i metadane; extract: także OCR stron skanu bez warstwy tekstu
    return handler.all_text(out) + "\n" + "\n".join(s.text for s in handler.extract(out))


def make_xlsx(path: Path) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws["A1"] = f"PESEL {PESEL}"
    ws["A2"] = f"e-mail {EMAIL}"
    wb.save(path)
    return path


def make_zipx(path: Path, tmp: Path) -> Path:
    with zipfile.ZipFile(path, "w") as zf:
        zf.write(make_contract(tmp / "c.docx"), "akta/umowa.docx")
        zf.writestr("akta/notatka.txt", f"Notatka.\n\nPESEL {PESEL}\ne-mail {EMAIL}\n")
    return path


def test_unchecked_detection_is_kept_in_docx_export(
    ready_client: TestClient, tmp_path: Path
) -> None:
    src = make_contract(tmp_path / "umowa.docx")
    item = _analyzed(ready_client, src)
    seg = next(s for s in item["segments"] if PESEL in s["text"])
    toggled = [{**d, "excluded": d["entity_type"] == "PL_PESEL"} for d in seg["detections"]]
    assert any(d["excluded"] for d in toggled)
    resp = ready_client.put(
        f"/api/documents/{item['id']}/detections",
        json={"segment_id": seg["id"], "detections": toggled},
    )
    assert resp.status_code == 200
    # licznik w podsumowaniu pomija odznaczone
    total = sum(len(s["detections"]) for s in item["segments"])
    assert resp.json()["detections"] == total - 1

    text = _export_text(ready_client, item["id"], tmp_path)
    assert PESEL in text  # odznaczone – zostaje w eksporcie
    assert EMAIL not in text  # zaznaczone – zanonimizowane
    assert sha256_of(src)  # oryginał nadal czytelny


@pytest.mark.parametrize(
    "make",
    [
        pytest.param(lambda p: make_contract(p / "umowa.docx"), id="docx"),
        pytest.param(lambda p: make_xlsx(p / "dane.xlsx"), id="xlsx"),
        pytest.param(lambda p: make_text_pdf(p / "wniosek.pdf"), id="pdf"),
        pytest.param(lambda p: make_zipx(p / "paczka.zipx", p), id="zipx"),
        pytest.param(lambda p: make_scan_pdf(p / "skan.pdf", p), id="pdf-ocr", marks=needs_ocr),
    ],
)
def test_export_skips_unchecked_type_in_every_format(
    ready_client: TestClient, tmp_path: Path, make
) -> None:  # type: ignore[no-untyped-def]
    src = make(tmp_path)
    before = sha256_of(src)
    item = _analyzed(ready_client, src)
    assert _detections(item, "PL_PESEL")

    # Wszystko zaznaczone: PESEL znika z eksportu.
    assert PESEL not in _export_text(ready_client, item["id"], tmp_path)

    # Odznacz wszystkie wykrycia typu PESEL – eksport ich nie rusza.
    resp = ready_client.put(
        f"/api/documents/{item['id']}/selection",
        json={"included": False, "entity_types": ["PL_PESEL"]},
    )
    assert resp.status_code == 200, resp.text
    assert all(d["excluded"] for d in _detections(resp.json(), "PL_PESEL"))
    text = _export_text(ready_client, item["id"], tmp_path)
    assert PESEL in text
    assert sha256_of(src) == before


def test_select_all_and_none(ready_client: TestClient, tmp_path: Path) -> None:
    item = _analyzed(ready_client, make_contract(tmp_path / "umowa.docx"))
    url = f"/api/documents/{item['id']}/selection"

    none = ready_client.put(url, json={"included": False}).json()
    assert all(d["excluded"] for s in none["segments"] for d in s["detections"])
    text = _export_text(ready_client, item["id"], tmp_path)
    assert PESEL in text and EMAIL in text

    every = ready_client.put(url, json={"included": True}).json()
    assert not any(d["excluded"] for s in every["segments"] for d in s["detections"])
    text = _export_text(ready_client, item["id"], tmp_path)
    assert PESEL not in text and EMAIL not in text


def test_selection_is_persisted_in_working_state(ready_client: TestClient, tmp_path: Path) -> None:
    item = _analyzed(ready_client, make_contract(tmp_path / "umowa.docx"))
    ready_client.put(
        f"/api/documents/{item['id']}/selection",
        json={"included": False, "entity_types": ["PL_PESEL"]},
    )
    # Inny plik w międzyczasie, potem ponowne pobranie (odświeżenie strony).
    _analyzed(ready_client, make_contract(tmp_path / "inna.docx"))
    again = ready_client.get(f"/api/documents/{item['id']}").json()
    assert all(d["excluded"] for d in _detections(again, "PL_PESEL"))


def test_unchecked_detection_with_note(ready_client: TestClient, tmp_path: Path) -> None:
    item = _analyzed(ready_client, make_contract(tmp_path / "umowa.docx"))
    ready_client.put(
        f"/api/documents/{item['id']}/selection",
        json={"included": False, "entity_types": ["PL_PESEL"]},
    )
    resp = ready_client.post(
        f"/api/documents/{item['id']}/export",
        json={"note": {"udip": True, "person": "Anna Urzędnik"}},
    )
    assert resp.status_code == 200, resp.text
    info = resp.json()["export"]
    assert info["note_added"] is True and info["note_values"] == 0
    out = tmp_path / info["filename"]
    out.write_bytes(ready_client.get(resp.json()["download_url"]).content)
    text = handler_for(out).all_text(out)
    assert "Anna Urzędnik" in text and PESEL in text and EMAIL not in text


def test_manual_addition_is_exported(ready_client: TestClient, tmp_path: Path) -> None:
    item = _analyzed(ready_client, make_contract(tmp_path / "umowa.docx"))
    seg = next(s for s in item["segments"] if s["text"] == "Umowa zlecenia")
    resp = ready_client.put(
        f"/api/documents/{item['id']}/detections",
        json={
            "segment_id": seg["id"],
            "detections": [{"entity_type": "PERSON", "start": 6, "end": 14, "manual": True}],
        },
    )
    assert resp.status_code == 200
    text = _export_text(ready_client, item["id"], tmp_path)
    assert "zlecenia" not in text and "<PERSON>" in text


def test_batch_keeps_review_selection(ready_client: TestClient, tmp_path: Path) -> None:
    item = _analyzed(ready_client, make_contract(tmp_path / "umowa.docx"))
    ready_client.put(
        f"/api/documents/{item['id']}/selection",
        json={"included": False, "entity_types": ["PL_PESEL"]},
    )
    job = ready_client.post(
        "/api/batch", json={"profile_id": item["profile_id"], "item_ids": [item["id"]]}
    ).json()
    final = _wait_job(ready_client, job)
    assert final["status"] == "done", final
    batch = final["result"]["batch"]
    archive = tmp_path / "wsad.zip"
    archive.write_bytes(ready_client.get(f"/api/batch/{batch}/download").content)
    with zipfile.ZipFile(archive) as zf:
        name = next(n for n in zf.namelist() if n.endswith(".docx"))
        out = tmp_path / name
        out.write_bytes(zf.read(name))
    text = handler_for(out).all_text(out)
    assert PESEL in text and EMAIL not in text


def test_text_anonymize_ignores_unchecked(ready_client: TestClient) -> None:
    pid = ready_client.get("/api/profiles").json()[0]["id"]
    text = f"PESEL {PESEL}, e-mail {EMAIL}"
    found = ready_client.post("/api/text/analyze", json={"text": text, "profile_id": pid}).json()
    detections = [{**d, "excluded": d["entity_type"] == "PL_PESEL"} for d in found["detections"]]
    resp = ready_client.post(
        "/api/text/anonymize",
        json={"text": text, "profile_id": pid, "detections": detections},
    )
    assert resp.status_code == 200, resp.text
    assert PESEL in resp.json()["text"] and EMAIL not in resp.json()["text"]

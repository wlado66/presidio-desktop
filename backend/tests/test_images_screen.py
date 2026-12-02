"""Ekran „Obrazy”: wykrycie i zakrycie PESEL oraz imienia i nazwiska na obrazie,
podgląd wyniku bez eksportu, ręczne prostokąty, eksport do nowego pliku, dziennik
i nienaruszony oryginał."""

from __future__ import annotations

import io
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from presidio_analyzer import AnalyzerEngine, PatternRecognizer
from test_pdf_images import NAME, PESEL, make_scan_image, needs_ocr
from tests_helpers import make_contract

from app.documents import ocr
from app.documents.image_files import ImageHandler
from app.workspace.files import sha256_of


@pytest.fixture(scope="module")
def analyzer() -> AnalyzerEngine:
    """Silnik testowy (bez modeli NER) z rozpoznawaczem osoby zastępującym model spaCy.

    W aplikacji imię i nazwisko wykrywa NER `pl_core_news_lg`; w testach modele nie są
    pobierane, więc osobę rozpoznaje lista wzorców dla typu PERSON.
    """
    from conftest import build_test_analyzer

    engine = build_test_analyzer()
    engine.registry.add_recognizer(
        PatternRecognizer(
            supported_entity="PERSON",
            deny_list=[NAME],
            supported_language="pl",
            name="TestPersonRecognizer",
        )
    )
    return engine


def _wait(client: TestClient, job_id: str) -> None:
    for _ in range(3000):
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["status"] in ("done", "error"):
            assert job["status"] == "done", job
            return
        time.sleep(0.01)
    raise AssertionError("zadanie nie skończyło się")


def _analyze(client: TestClient, item_id: str) -> dict:  # type: ignore[type-arg]
    pid = client.get("/api/profiles").json()[0]["id"]
    job = client.post(f"/api/documents/{item_id}/analyze", json={"profile_id": pid}).json()
    _wait(client, job["id"])
    item = client.get(f"/api/documents/{item_id}").json()
    assert item["status"] == "review"
    return item  # type: ignore[no-any-return]


def _ocr_text(data: bytes) -> str:
    with Image.open(io.BytesIO(data)) as img:
        return ocr.build_text(ocr.ocr_words(img.convert("RGB")))[0]


def _is_black(pixel: tuple[int, ...]) -> bool:
    return all(c < 40 for c in pixel[:3])


@needs_ocr
def test_image_pesel_and_name_detected_and_covered(
    ready_client: TestClient, tmp_path: Path
) -> None:
    folder = tmp_path / "oryginaly"
    folder.mkdir()
    src = make_scan_image(folder / "wniosek.png")
    before_hash, before_bytes = sha256_of(src), src.read_bytes()
    before_mtime = src.stat().st_mtime_ns

    resp = ready_client.post("/api/documents/open-path", json={"path": str(src)})
    assert resp.status_code == 201, resp.text
    item = _analyze(ready_client, resp.json()["id"])
    detections = {(d["entity_type"], d["text"]) for s in item["segments"] for d in s["detections"]}
    assert ("PL_PESEL", PESEL) in detections
    assert ("PERSON", NAME) in detections

    # podgląd wyniku: wykryte wartości zamalowane, reszta obrazu czytelna
    preview = ready_client.get(f"/api/documents/{item['id']}/pages/0/preview")
    assert preview.status_code == 200 and preview.content.startswith(b"\x89PNG")
    assert preview.headers["cache-control"] == "no-store"
    preview_text = _ocr_text(preview.content)
    assert PESEL not in preview_text and "Kowalski" not in preview_text
    assert "Sprawa dotyczy" in preview_text
    assert not (tmp_path / "oryginaly" / "wniosek_zanonimizowany.png").exists()

    # ramka wykrycia PESEL (z /pages) jest w podglądzie czarna
    page = ready_client.get(f"/api/documents/{item['id']}/pages").json()[0]
    seg = next(s for s in item["segments"] if s["id"] == page["segment_id"])
    pesel = next(d for d in seg["detections"] if d["entity_type"] == "PL_PESEL")
    word = next(w for w in page["words"] if w["start"] <= pesel["start"] < w["end"])
    with Image.open(io.BytesIO(preview.content)) as img:
        x0, y0, x1, y1 = word["box"]
        center = (int((x0 + x1) / 2 * img.width), int((y0 + y1) / 2 * img.height))
        assert _is_black(img.convert("RGB").getpixel(center))

    # eksport do osobnego folderu: nowy plik, oryginał bez zmian
    out_dir = tmp_path / "eksport"
    out_dir.mkdir()
    resp = ready_client.post(
        f"/api/documents/{item['id']}/export", json={"target_dir": str(out_dir)}
    )
    assert resp.status_code == 200, resp.text
    info = resp.json()["export"]
    assert info["original_unchanged"] is True and info["leaked_values"] == 0
    exported = out_dir / "wniosek_zanonimizowany.png"
    assert info["saved_to"] == str(exported) and exported.is_file()
    text = ImageHandler().all_text(exported)
    assert PESEL not in text and "Kowalski" not in text and "Sprawa dotyczy" in text

    assert sha256_of(src) == before_hash and src.read_bytes() == before_bytes
    assert src.stat().st_mtime_ns == before_mtime
    assert sorted(p.name for p in folder.iterdir()) == ["wniosek.png"]

    ops = [e["operation"] for e in ready_client.get("/api/audit").json()["entries"]]
    assert "analyze_document" in ops and "export_document" in ops


@needs_ocr
def test_unchecked_detection_stays_visible_in_preview(
    ready_client: TestClient, tmp_path: Path
) -> None:
    src = make_scan_image(tmp_path / "zdjecie.png")
    resp = ready_client.post("/api/documents/upload", files={"files": (src.name, src.read_bytes())})
    item = _analyze(ready_client, resp.json()[0]["id"])
    seg = next(s for s in item["segments"] if s["detections"])
    toggled = [{**d, "excluded": d["entity_type"] == "PERSON"} for d in seg["detections"]]
    r = ready_client.put(
        f"/api/documents/{item['id']}/review",
        json={"action": "exclude", "segments": [{"segment_id": seg["id"], "detections": toggled}]},
    )
    assert r.status_code == 200, r.text
    preview = ready_client.get(f"/api/documents/{item['id']}/pages/0/preview").content
    text = _ocr_text(preview)
    assert "Kowalski" in text and PESEL not in text


def test_manual_rectangle_in_preview_and_export(
    ready_client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Obraz bez tekstu (OCR niepotrzebny): ręczny prostokąt zamalowany w podglądzie
    i w eksporcie."""
    monkeypatch.setattr(ocr, "ocr_words", lambda image: [])
    src = tmp_path / "zdjecie.bmp"
    Image.new("RGB", (200, 100), (255, 255, 255)).save(src)
    before = sha256_of(src)
    resp = ready_client.post("/api/documents/upload", files={"files": (src.name, src.read_bytes())})
    assert resp.status_code == 201, resp.text
    item_id = resp.json()[0]["id"]
    region = {"page": 0, "x0": 0.25, "y0": 0.2, "x1": 0.75, "y1": 0.8}
    r = ready_client.put(
        f"/api/documents/{item_id}/review", json={"action": "add_area", "regions": [region]}
    )
    assert r.status_code == 200, r.text

    preview = ready_client.get(f"/api/documents/{item_id}/pages/0/preview")
    with Image.open(io.BytesIO(preview.content)) as img:
        rgb = img.convert("RGB")
        assert _is_black(rgb.getpixel((100, 50)))
        assert rgb.getpixel((10, 10)) == (255, 255, 255)
    assert ready_client.get(f"/api/documents/{item_id}/pages/5/preview").status_code == 415

    _analyze(ready_client, item_id)
    body = ready_client.post(f"/api/documents/{item_id}/export", json={}).json()
    assert body["export"]["filename"] == "zdjecie_zanonimizowany.bmp"
    with Image.open(io.BytesIO(ready_client.get(body["download_url"]).content)) as img:
        assert _is_black(img.convert("RGB").getpixel((100, 50)))
    assert sha256_of(src) == before


def test_preview_only_for_images(ready_client: TestClient, tmp_path: Path) -> None:
    docx = make_contract(tmp_path / "umowa.docx")
    resp = ready_client.post(
        "/api/documents/upload", files={"files": (docx.name, docx.read_bytes())}
    )
    item_id = resp.json()[0]["id"]
    assert ready_client.get(f"/api/documents/{item_id}/pages/0/preview").status_code == 415

"""Skany PDF: każda strona eksportu ma warstwę OCR, także strona bez redakcji.

Strony bez redakcji przechodzą kontrolę wykryć: dane z warstwy OCR, których nie było
w przeglądzie, wstrzymują eksport i trafiają do przeglądu do decyzji użytkownika.
"""

import io
import zipfile
from pathlib import Path

import pdfplumber
import pymupdf
from fastapi.testclient import TestClient
from PIL import Image
from test_pdf_images import needs_ocr
from test_review_selection import _analyzed, _wait_job

from app.documents.registry import handler_for
from app.workspace.files import sha256_of
from app.workspace.ocr_check import RECOGNIZER

PESEL = "44051401359"
PESEL_2 = "85031212343"
NAME = "Jan Kowalski"
PAGES = [
    ["Protokol posiedzenia komisji rewizyjnej.", "Sprawa dotyczy budzetu miasta."],
    [f"Wnioskodawca: {NAME}, PESEL {PESEL}.", "Wniosek o wydanie zaswiadczenia."],
    ["Uzasadnienie decyzji administracyjnej.", "Termin odwolania wynosi czternascie dni."],
]

pytestmark = needs_ocr


def _scan_page(doc: pymupdf.Document, lines: list[str], tmp: Path, n: int) -> None:
    src = pymupdf.open()
    page = src.new_page()
    for i, line in enumerate(lines):
        page.insert_text((72, 100 + 40 * i), line, fontname="helv", fontsize=16)
    pix = page.get_pixmap(dpi=200)
    image = tmp / f"strona{n}.png"
    Image.frombytes("RGB", (pix.width, pix.height), pix.samples).save(image)
    out = doc.new_page()
    out.insert_image(out.rect, filename=str(image))


def make_multi_scan(path: Path, tmp: Path, pages: list[list[str]] = PAGES) -> Path:
    doc = pymupdf.open()
    for n, lines in enumerate(pages):
        _scan_page(doc, lines, tmp, n)
    doc.save(str(path))
    return path


def _page_texts(data: bytes) -> list[str]:
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        return [p.extract_text() or "" for p in pdf.pages]


def _spans(text: str) -> list[tuple[int, int, str]]:
    out = []
    for value, label in ((NAME, "<PERSON>"), (PESEL, "<PL_PESEL>")):
        i = text.find(value)
        if i >= 0:
            out.append((i, i + len(value), label))
    return out


def _export(client: TestClient, item_id: str) -> tuple[int, dict]:  # type: ignore[type-arg]
    resp = client.post(f"/api/documents/{item_id}/export", json={})
    return resp.status_code, resp.json()


# --- obsługa formatu ------------------------------------------------------------------
def test_every_scan_page_searchable_when_only_one_redacted(tmp_path: Path) -> None:
    src = make_multi_scan(tmp_path / "skan.pdf", tmp_path)
    before = sha256_of(src)
    handler = handler_for(src)
    segments = handler.extract(src)
    assert [s.id for s in segments] == ["p0", "p1", "p2"]
    out = tmp_path / "wynik.pdf"
    layers = handler.write_spans(src, out, {}, {"p1": _spans(segments[1].text)})

    # warstwy OCR stron bez redakcji wracają do kontroli wykryć
    assert sorted(layers) == ["p0", "p2"]
    texts = _page_texts(out.read_bytes())
    assert len(texts) == 3
    assert "komisji" in texts[0] and "budzetu" in texts[0]
    assert "Wnioskodawca" in texts[1] and "zaswiadczenia" in texts[1]
    assert "Uzasadnienie" in texts[2] and "odwolania" in texts[2]
    joined = "\n".join(texts)
    assert PESEL not in joined and "Kowalski" not in joined
    assert sha256_of(src) == before


def test_scan_without_any_redaction_still_searchable(tmp_path: Path) -> None:
    src = make_multi_scan(tmp_path / "skan.pdf", tmp_path, PAGES[::2])
    out = tmp_path / "wynik.pdf"
    handler_for(src).write(src, out, {})
    texts = _page_texts(out.read_bytes())
    assert "komisji" in texts[0] and "Uzasadnienie" in texts[1]


def test_mixed_pdf_text_page_is_not_ocr_again(tmp_path: Path) -> None:
    src = tmp_path / "mieszany.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 100), "Strona z warstwa tekstu, bez skanu.", fontname="helv", fontsize=12)
    _scan_page(doc, PAGES[2], tmp_path, 1)
    doc.save(str(src))
    out = tmp_path / "wynik.pdf"
    layers = handler_for(src).write_spans(src, out, {}, {})
    assert list(layers) == ["p1"]  # tylko skan przeszedł OCR
    with pymupdf.open(str(out)) as result:
        fonts = {f[3] for f in result[0].get_fonts()}
        assert "GlyphLessFont" not in fonts  # czcionka warstwy OCR Tesseracta
        assert result[0].get_text().strip() == "Strona z warstwa tekstu, bez skanu."
        assert "Uzasadnienie" in result[1].get_text()


# --- eksport z kontrolą wykryć ----------------------------------------------------------
def test_export_multi_page_scan_searchable_without_pii(
    ready_client: TestClient, tmp_path: Path
) -> None:
    src = make_multi_scan(tmp_path / "skan.pdf", tmp_path)
    before = sha256_of(src)
    item = _analyzed(ready_client, src)
    assert any(d["entity_type"] == "PL_PESEL" for d in item["segments"][1]["detections"])
    status, body = _export(ready_client, item["id"])
    assert status == 200, body
    assert body["export"]["leaked_values"] == 0 and body["export"]["original_unchanged"]
    texts = _page_texts(ready_client.get(body["download_url"]).content)
    assert "komisji" in texts[0] and "Wnioskodawca" in texts[1] and "Uzasadnienie" in texts[2]
    # (testowy silnik NLP bez modelu nie wykrywa osób, tylko wzorce, np. PESEL)
    assert PESEL not in "\n".join(texts)
    assert sha256_of(src) == before


def _drop_page_detections(client: TestClient, item: dict, seg_id: str) -> None:  # type: ignore[type-arg]
    resp = client.put(
        f"/api/documents/{item['id']}/detections", json={"segment_id": seg_id, "detections": []}
    )
    assert resp.status_code == 200, resp.text


def test_unreviewed_pii_on_unredacted_page_goes_to_review(
    ready_client: TestClient, tmp_path: Path
) -> None:
    pages = [PAGES[1], ["Pelnomocnik strony.", f"PESEL pelnomocnika {PESEL_2}."]]
    src = make_multi_scan(tmp_path / "skan.pdf", tmp_path, pages)
    before = sha256_of(src)
    item = _analyzed(ready_client, src)
    # Strona 2 bez wykryć w przeglądzie (np. usunięte ręcznie): nic tam nie redagujemy.
    _drop_page_detections(ready_client, item, "p1")

    status, body = _export(ready_client, item["id"])
    assert status == 409, body
    assert "Kontrola OCR" in body["detail"]
    item = ready_client.get(f"/api/documents/{item['id']}").json()
    added = item["segments"][1]["detections"]
    assert added and all(d["explanation"]["recognizer"] == RECOGNIZER for d in added)
    assert any(PESEL_2 in (d["text"] or "") for d in added)
    assert not item["exports"]  # wstrzymany eksport nie został wydany

    # Nowe wykrycia są zaznaczone: drugi eksport redaguje też stronę 2.
    status, body = _export(ready_client, item["id"])
    assert status == 200, body
    texts = _page_texts(ready_client.get(body["download_url"]).content)
    assert "Wnioskodawca" in texts[0] and "Pelnomocnik" in texts[1]
    assert PESEL not in "\n".join(texts) and PESEL_2 not in "\n".join(texts)
    assert sha256_of(src) == before


def test_unchecked_ocr_check_detection_is_users_decision(
    ready_client: TestClient, tmp_path: Path
) -> None:
    pages = [PAGES[0], ["Pelnomocnik strony.", f"PESEL pelnomocnika {PESEL_2}."]]
    item = _analyzed(ready_client, make_multi_scan(tmp_path / "skan.pdf", tmp_path, pages))
    _drop_page_detections(ready_client, item, "p1")
    assert _export(ready_client, item["id"])[0] == 409
    ready_client.put(f"/api/documents/{item['id']}/selection", json={"included": False})

    # Odznaczone świadomie: eksport przechodzi (bez pętli), strona 2 jest przeszukiwalna.
    status, body = _export(ready_client, item["id"])
    assert status == 200, body
    texts = _page_texts(ready_client.get(body["download_url"]).content)
    assert "Pelnomocnik" in texts[1] and PESEL_2 in texts[1]


def test_zipx_scan_pdf_pages_searchable(ready_client: TestClient, tmp_path: Path) -> None:
    pdf = make_multi_scan(tmp_path / "akt.pdf", tmp_path, PAGES[:2])
    pkg = tmp_path / "paczka.zipx"
    with zipfile.ZipFile(pkg, "w") as zf:
        zf.write(pdf, "akta/skan.pdf")
    before = sha256_of(pkg)
    item = _analyzed(ready_client, pkg)
    status, body = _export(ready_client, item["id"])
    assert status == 200, body
    with zipfile.ZipFile(io.BytesIO(ready_client.get(body["download_url"]).content)) as zf:
        texts = _page_texts(zf.read("akta/skan.pdf"))
    assert "komisji" in texts[0] and "Wnioskodawca" in texts[1]
    assert PESEL not in "\n".join(texts)
    assert sha256_of(pkg) == before


def test_batch_holds_file_with_unreviewed_pii(ready_client: TestClient, tmp_path: Path) -> None:
    pages = [PAGES[0], ["Pelnomocnik strony.", f"PESEL pelnomocnika {PESEL_2}."]]
    src = make_multi_scan(tmp_path / "skan.pdf", tmp_path, pages)
    before = sha256_of(src)
    item = _analyzed(ready_client, src)
    _drop_page_detections(ready_client, item, "p1")
    job = ready_client.post(
        "/api/batch", json={"profile_id": item["profile_id"], "item_ids": [item["id"]]}
    ).json()
    final = _wait_job(ready_client, job)
    assert final["status"] == "done", final
    row = final["result"]["rows"][0]
    assert row["kod"] == "check" and "Kontrola OCR" in row["status"]
    archive = ready_client.get(f"/api/batch/{final['result']['batch']}/download").content
    with zipfile.ZipFile(io.BytesIO(archive)) as zf:
        assert not any(n.endswith(".pdf") for n in zf.namelist())  # nic nie wydano po cichu
    assert sha256_of(src) == before

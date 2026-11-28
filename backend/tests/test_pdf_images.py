"""PDF (redakcja tekstu, skany z OCR) i obrazy."""

import io
import zipfile
from pathlib import Path

import pdfplumber
import pymupdf
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from tests_helpers import make_contract

from app.documents import ocr
from app.documents.registry import handler_for
from app.workspace.files import sha256_of

PESEL = "44051401359"
NAME = "Jan Kowalski"
LINES = [f"Wnioskodawca: {NAME}, PESEL {PESEL}.", "Sprawa dotyczy budzetu miasta na 2026 rok."]
needs_ocr = pytest.mark.skipif(not ocr.available(), reason="brak Tesseract z jezykami pol+eng")


def make_text_pdf(path: Path) -> Path:
    doc = pymupdf.open()
    page = doc.new_page()
    for i, line in enumerate(LINES):
        page.insert_text((72, 100 + 30 * i), line, fontname="helv", fontsize=12)
    page.add_text_annot((300, 300), f"Notatka {NAME}")
    doc.embfile_add("zalacznik.txt", f"PESEL {PESEL}".encode())
    doc.set_metadata({"author": NAME, "title": f"Wniosek {NAME}"})
    doc.save(str(path))
    return path


def make_scan_image(path: Path) -> Path:
    doc = pymupdf.open()
    page = doc.new_page()
    for i, line in enumerate(LINES):
        page.insert_text((72, 100 + 40 * i), line, fontname="helv", fontsize=16)
    pix = page.get_pixmap(dpi=200)
    Image.frombytes("RGB", (pix.width, pix.height), pix.samples).save(path)
    return path


def make_scan_pdf(path: Path, tmp: Path) -> Path:
    image = make_scan_image(tmp / "skan.png")
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_image(page.rect, filename=str(image))
    doc.save(str(path))
    return path


def _spans(text: str) -> list[tuple[int, int, str]]:
    out = []
    for value, label in ((NAME, "<PERSON>"), (PESEL, "<PL_PESEL>")):
        i = text.find(value)
        if i >= 0:
            out.append((i, i + len(value), label))
    return out


def test_text_pdf_true_redaction_stays_searchable(tmp_path: Path) -> None:
    src = make_text_pdf(tmp_path / "wniosek.pdf")
    handler = handler_for(src)
    segments = handler.extract(src)
    assert [s.location for s in segments] == ["Strona 1"]
    assert PESEL in segments[0].text
    assert any("Załączniki" in w for w in handler.warnings(src))
    out = tmp_path / "wynik.pdf"
    handler.write_spans(src, out, {}, {"p0": _spans(segments[0].text)})

    # Test obowiązkowy: pdfplumber nie znajduje żadnej zredagowanej wartości.
    with pdfplumber.open(str(out)) as pdf:
        text = "\n".join(p.extract_text() or "" for p in pdf.pages)
        assert PESEL not in text and "Kowalski" not in text
        assert "budzetu miasta" in text  # reszta strony nadal jest tekstem
        assert not any(NAME in str(v) for v in (pdf.metadata or {}).values())
    with pymupdf.open(str(out)) as doc:
        assert doc.embfile_count() == 0
        assert doc[0].first_annot is None
        assert not doc.metadata.get("author")
        assert "Kowalski" not in doc.tobytes().decode("latin-1")  # brak historii zmian
    assert PESEL not in handler.all_text(out)


def test_text_pdf_write_from_replacements(tmp_path: Path) -> None:
    src = make_text_pdf(tmp_path / "a.pdf")
    handler = handler_for(src)
    seg = handler.extract(src)[0]
    out = tmp_path / "b.pdf"
    handler.write(src, out, {"p0": seg.text.replace(PESEL, "<PL_PESEL>")})
    assert PESEL not in handler.all_text(out)


def test_pdf_note_on_last_page(tmp_path: Path) -> None:
    src = make_text_pdf(tmp_path / "a.pdf")
    handler = handler_for(src)
    note = ["Wyłączenia jawności dokonał(a): Anna Urzędnik. Podstawa prawna: art. 5 ust. 2."]
    assert handler.append_note(src, note) is True
    text = handler.all_text(src)
    assert "Anna Urzędnik" in text and "Podstawa prawna" in text


@needs_ocr
def test_scanned_pdf_is_painted_and_ocr_layer_has_no_pii(tmp_path: Path) -> None:
    src = make_scan_pdf(tmp_path / "skan.pdf", tmp_path)
    handler = handler_for(src)
    segments = handler.extract(src)
    assert segments[0].location == "Strona 1 (skan, OCR)"
    assert PESEL in segments[0].text
    assert any("OCR" in w for w in handler.warnings(src))
    out = tmp_path / "wynik.pdf"
    handler.write_spans(src, out, {}, {"p0": _spans(segments[0].text)})
    text = handler.all_text(out)
    assert PESEL not in text and "Kowalski" not in text
    assert "Wnioskodawca" in text  # warstwa tekstu z OCR: przeszukiwalny


@needs_ocr
def test_image_painted_without_metadata(tmp_path: Path) -> None:
    src = make_scan_image(tmp_path / "zdjecie.png")
    handler = handler_for(src)
    segments = handler.extract(src)
    assert PESEL in segments[0].text
    out = tmp_path / "wynik.png"
    handler.write_spans(src, out, {}, {"f0": _spans(segments[0].text)})
    assert PESEL not in handler.all_text(out)
    with Image.open(out) as img:
        assert not img.info.get("exif")


def test_documents_info_reports_pdf_and_ocr(ready_client: TestClient) -> None:
    info = ready_client.get("/api/documents/info").json()
    assert ".pdf" in info["extensions"] and ".png" in info["extensions"]
    assert isinstance(info["ocr_available"], bool)


def test_pdf_full_flow_keeps_original(ready_client: TestClient, tmp_path: Path) -> None:
    src = make_text_pdf(tmp_path / "wniosek.pdf")
    before = sha256_of(src)
    resp = ready_client.post("/api/documents/upload", files={"files": (src.name, src.read_bytes())})
    item = resp.json()[0]
    pid = ready_client.get("/api/profiles").json()[0]["id"]
    ready_client.post(f"/api/documents/{item['id']}/analyze", json={"profile_id": pid})
    for _ in range(500):
        full = ready_client.get(f"/api/documents/{item['id']}").json()
        if full["status"] == "review":
            break
    body = ready_client.post(
        f"/api/documents/{item['id']}/export",
        json={"note": {"udip": True, "person": "Anna Urzędnik"}},
    ).json()
    assert body["export"]["filename"] == "wniosek_zanonimizowany.pdf"
    assert body["export"]["leaked_values"] == 0 and body["export"]["original_unchanged"]
    pdf_bytes = ready_client.get(body["download_url"]).content
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        text = "\n".join(p.extract_text() or "" for p in pdf.pages)
    assert PESEL not in text and "Anna Urzędnik" in text
    assert sha256_of(src) == before


def test_legislator_package_includes_redacted_pdfs(
    ready_client: TestClient, tmp_path: Path
) -> None:
    pdf = make_text_pdf(tmp_path / "akt.pdf")
    pkg = tmp_path / "Zarzadzenie.zipx"
    with zipfile.ZipFile(pkg, "w") as zf:
        zf.write(pdf, "akt.pdf")
        zf.write(pdf, "Zalacznik1.pdf")
        zf.writestr("akt.xml", "<zarzadzenie/>")
        zf.write(make_contract(tmp_path / "c.docx"), "Content/LegalAct.dat")
        zf.writestr("Properties/properties.xml", "<FileProperties/>")
    resp = ready_client.post("/api/documents/upload", files={"files": (pkg.name, pkg.read_bytes())})
    item = resp.json()[0]
    pid = ready_client.get("/api/profiles").json()[0]["id"]
    ready_client.post(f"/api/documents/{item['id']}/analyze", json={"profile_id": pid})
    for _ in range(500):
        if ready_client.get(f"/api/documents/{item['id']}").json()["status"] == "review":
            break
    body = ready_client.post(f"/api/documents/{item['id']}/export", json={}).json()
    with zipfile.ZipFile(io.BytesIO(ready_client.get(body["download_url"]).content)) as zf:
        assert sorted(zf.namelist()) == ["Zalacznik1.pdf", "akt.docx", "akt.pdf"]
        for name in ("akt.pdf", "Zalacznik1.pdf"):
            with pdfplumber.open(io.BytesIO(zf.read(name))) as p:
                assert PESEL not in (p.pages[0].extract_text() or "")


def test_profiles_include_legal_acts(ready_client: TestClient) -> None:
    names = [p["name"] for p in ready_client.get("/api/profiles").json()]
    assert "Akty prawne" in names

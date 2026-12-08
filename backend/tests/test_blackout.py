"""Tryb eksportu „Czarne zacienienie”: po eksporcie oryginalnych danych nie da się znaleźć.

Dla każdego formatu szukamy wykrytych wartości w tekście, w surowym XML pakietów
DOCX/XLSX i w tekście PDF (pdfplumber) – nic nie może zostać.
"""

import io
import time
import zipfile
from pathlib import Path

import docx
import openpyxl
import pdfplumber
import pytest
from fastapi.testclient import TestClient
from openpyxl.comments import Comment
from test_pdf_images import _spans, make_scan_image, make_scan_pdf, make_text_pdf, needs_ocr
from tests_helpers import make_contract

from app.documents.base import MARK, MASK
from app.documents.registry import handler_for
from app.text.service import Detection
from app.workspace import masking
from app.workspace.files import sha256_of

PESEL = "44051401359"
EMAIL = "jan.kowalski@example.com"
NIP = "123-456-32-18"
OFFICER = "Anna Urzędnik"
BLACKOUT = {"style": "blackout"}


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
    item = resp.json()[0]
    pid = client.get("/api/profiles").json()[0]["id"]
    job = client.post(f"/api/documents/{item['id']}/analyze", json={"profile_id": pid}).json()
    assert _wait_job(client, job)["status"] == "done"
    return item


def _export(client: TestClient, item: dict, **body: object) -> tuple[dict, bytes]:  # type: ignore[type-arg]
    resp = client.post(f"/api/documents/{item['id']}/export", json={"masking": BLACKOUT, **body})
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["export"]["style"] == "blackout"
    assert data["export"]["leaked_values"] == 0
    assert data["export"]["original_unchanged"] is True
    return data["export"], client.get(data["download_url"]).content


def _detected(client: TestClient, item: dict) -> set[str]:  # type: ignore[type-arg]
    full = client.get(f"/api/documents/{item['id']}").json()
    return {
        s["text"][d["start"] : d["end"]]
        for s in full["segments"]
        for d in s["detections"]
        if not d["excluded"]
    }


def _package_xml(data: bytes, only: str = "") -> str:
    """XML pakietu Office: wszystkie części (także nagłówki, komentarze, metadane) albo
    tylko części o nazwie zaczynającej się od `only`."""
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        return "\n".join(
            zf.read(n).decode("utf-8", errors="replace")
            for n in zf.namelist()
            if n.endswith((".xml", ".rels")) and n.startswith(only)
        )


SHADE = 'w:fill="000000"'
NBSP = "\u00a0"  # spacja niełamiąca: maska w eksporcie
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _shaded(data: bytes) -> bool:
    """Czarne cieniowanie w treści (szablon python-docx ma czarne tła w stylach tabel)."""
    return SHADE in _package_xml(data, "word/document.xml")


# --- logika zacienienia -----------------------------------------------------------------
def test_blackout_same_length_and_fixed_length() -> None:
    text = f"PESEL {PESEL}, adres\tul. Polna 1\n00-001"
    dets = [
        Detection(entity_type="PL_PESEL", start=6, end=17),
        Detection(entity_type="LOCATION", start=26, end=len(text)),
        Detection(entity_type="ADDRESS", start=30, end=len(text)),  # nakłada się: jeden zakres
    ]
    new, spans, entries = masking.blackout(text, dets)
    assert len(new) == len(text)
    assert PESEL not in new and "Polna" not in new
    assert new[:6] == "PESEL " and new[6:17] == MARK * 11  # znacznik, w eksporcie: U+00A0
    assert "\n" in new  # łamanie wiersza zostaje
    assert [(a, b) for a, b, _ in spans] == [(6, 17), (26, len(text))]
    assert entries[1].entity_types == ["LOCATION", "ADDRESS"]
    for e in entries:  # mapowanie odtwarza oryginał
        assert text[e.start : e.end] == e.value

    fixed, _, entries = masking.blackout(text, dets, 8)
    assert fixed.startswith("PESEL " + MARK * 8 + ", adres")
    assert fixed[entries[0].masked_start : entries[0].masked_end] == MARK * 8
    assert fixed[entries[1].masked_start : entries[1].masked_end] == MARK * 8


def test_masking_preferences(ready_client: TestClient) -> None:
    assert ready_client.get("/api/preferences/masking").json() == {
        "style": "labels",
        "block_length": None,
    }
    resp = ready_client.put(
        "/api/preferences/masking", json={"style": "blackout", "block_length": 8}
    )
    assert resp.status_code == 200
    assert ready_client.get("/api/preferences/masking").json()["block_length"] == 8
    bad = ready_client.put("/api/preferences/masking", json={"style": "x"})
    assert bad.status_code == 422


# --- DOCX ---------------------------------------------------------------------------------
def make_full_docx(path: Path) -> Path:
    make_contract(path)
    d = docx.Document(str(path))
    d.sections[0].header.paragraphs[0].text = f"Sprawa PESEL {PESEL}"
    d.sections[0].footer.add_paragraph(f"Kontakt: {EMAIL}")
    # spacja niełamiąca w oryginale nie jest maską: zostaje bez cieniowania
    d.add_paragraph(f"Termin: 14{NBSP}dni.")
    para = d.add_paragraph("Uwagi do umowy.")
    d.add_comment(para.runs, text=f"Sprawdź PESEL {PESEL}", author="Jan Kowalski")
    d.core_properties.author = "Jan Kowalski"
    d.core_properties.title = f"Umowa {PESEL}"
    d.save(str(path))
    return path


def test_docx_blackout_leaves_no_original_data(ready_client: TestClient, tmp_path: Path) -> None:
    src = make_full_docx(tmp_path / "umowa.docx")
    before = sha256_of(src)
    item = _analyzed(ready_client, src)
    values = _detected(ready_client, item)
    assert {PESEL, EMAIL, NIP} <= values
    info, data = _export(ready_client, item, note={"udip": True, "person": OFFICER})

    xml = _package_xml(data)
    for value in values:
        assert value not in xml
    assert "Kowalski" not in xml  # metadane i autor komentarza też usunięte
    assert "\u2588" not in xml and MARK not in xml  # ani „█”, ani wewnętrzny znacznik
    assert NBSP * len(PESEL) in xml
    assert _shaded(data) and 'w:color w:val="000000"' in xml
    doc = docx.Document(io.BytesIO(data))
    shaded = [r for p in doc.paragraphs for r in p.runs if r._r.find(".//{*}shd") is not None]
    # maska: wyłącznie spacje niełamiące z czarnym cieniowaniem (bez „?” i bez czcionki)
    assert shaded and all(r.text and set(r.text) == {NBSP} for r in shaded)
    for r in shaded:
        shd = r._r.find(".//{*}shd")
        assert shd.get(f"{{{W_NS}}}val") == "clear" and shd.get(f"{{{W_NS}}}fill") == "000000"
        assert r._r.find(".//{*}rFonts") is None
    bold = next(r for r in shaded if r.text == NBSP * len(PESEL))
    assert bold.bold  # formatowanie fragmentu zostaje
    # maski w nagłówku i stopce też zacienione
    for part in (doc.sections[0].header, doc.sections[0].footer):
        runs = [r for p in part.paragraphs for r in p.runs]
        assert any(r._r.find(".//{*}shd") is not None and NBSP in r.text for r in runs)
    term = next(p for p in doc.paragraphs if p.text.startswith("Termin"))
    assert term.text == f"Termin: 14{NBSP}dni." and not any(
        r._r.find(".//{*}shd") is not None for r in term.runs
    )
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "?" not in text  # Word nie pokaże „?” w miejscu maski
    assert "Klient: PESEL " in text and OFFICER in doc.paragraphs[-1].text  # przypis UDIP
    assert sha256_of(src) == before  # oryginał nietknięty

    # Mapowanie zacienienia zostaje tylko w pliku roboczym.
    full = ready_client.get(f"/api/documents/{item['id']}").json()
    mapping = full["masking_maps"][-1]
    assert mapping["export"] == info["filename"]
    mapped = {e["value"] for entries in mapping["segments"].values() for e in entries}
    assert values <= mapped
    segments = {s["id"]: s["text"] for s in full["segments"]}
    for seg_id, entries in mapping["segments"].items():
        for e in entries:
            assert segments[seg_id][e["start"] : e["end"]] == e["value"]

    # Dziennik: tryb zapisany, bez wartości.
    entry = next(
        e
        for e in ready_client.get("/api/audit").json()["entries"]
        if e["operation"] == "export_document"
    )
    assert entry["mode"] == "blackout"
    assert PESEL not in str(entry)


def test_docx_labels_mode_unchanged(ready_client: TestClient, tmp_path: Path) -> None:
    item = _analyzed(ready_client, make_contract(tmp_path / "umowa.docx"))
    body = ready_client.post(f"/api/documents/{item['id']}/export", json={}).json()
    assert body["export"]["style"] == "labels"
    data = ready_client.get(body["download_url"]).content
    xml = _package_xml(data)
    assert PESEL not in xml
    assert MARK not in xml
    assert not _shaded(data)
    full = ready_client.get(f"/api/documents/{item['id']}").json()
    assert full["masking_maps"] == []
    entry = ready_client.get("/api/audit").json()["entries"][0]
    assert entry["operation"] == "export_document" and entry["mode"] == "labels"


def test_docx_blackout_fixed_length(ready_client: TestClient, tmp_path: Path) -> None:
    item = _analyzed(ready_client, make_contract(tmp_path / "umowa.docx"))
    _, data = _export(ready_client, item, masking={"style": "blackout", "block_length": 8})
    doc = docx.Document(io.BytesIO(data))
    text = "\n".join(p.text for p in doc.paragraphs)
    assert f"PESEL {NBSP * 8}," in text and PESEL not in text


# --- XLSX ---------------------------------------------------------------------------------
def test_xlsx_blackout_leaves_no_original_data(ready_client: TestClient, tmp_path: Path) -> None:
    src = tmp_path / "lista.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Lista"
    ws["A1"] = "Opis"
    ws["B1"] = f"Klient PESEL {PESEL}"
    ws["B2"] = int(PESEL)  # liczba
    ws["B3"] = EMAIL
    ws["A1"].comment = Comment(f"PESEL {PESEL}", "Jan Kowalski")
    wb.properties.creator = "Jan Kowalski"
    wb.save(src)
    item = _analyzed(ready_client, src)
    values = _detected(ready_client, item)
    assert {PESEL, EMAIL} <= values
    _, data = _export(ready_client, item)

    xml = _package_xml(data)
    for value in values:
        assert value not in xml
    assert "Kowalski" not in xml
    out = openpyxl.load_workbook(io.BytesIO(data), rich_text=True)
    ws = out["Lista"]
    assert "\u2588" not in xml and MARK not in xml
    for ref in ("B2", "B3"):  # cała komórka zacieniona: spacje niełamiące na czarnym tle
        assert set(str(ws[ref].value)) == {MASK}
        assert ws[ref].fill.fill_type == "solid"
        assert ws[ref].fill.start_color.rgb == "FF000000"
        assert ws[ref].font.color.rgb == "FF000000"
    # fragment: maska ze spacji niełamiących, czarne wypełnienie, reszta tekstu biała
    assert ws["B1"].value == f"Klient PESEL {MASK * len(PESEL)}"
    assert ws["B1"].fill.fill_type == "solid"
    assert ws["B1"].fill.start_color.rgb == "FF000000"
    assert ws["B1"].font.color.rgb == "FFFFFFFF"
    assert ws["A1"].value == "Opis"


# --- PDF i obrazy -------------------------------------------------------------------------
def test_text_pdf_blackout_leaves_no_text(ready_client: TestClient, tmp_path: Path) -> None:
    src = make_text_pdf(tmp_path / "wniosek.pdf")
    item = _analyzed(ready_client, src)
    values = _detected(ready_client, item)
    assert PESEL in values
    _, data = _export(ready_client, item, note={"udip": True, "person": OFFICER})
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        text = "\n".join(p.extract_text() or "" for p in pdf.pages)
        chars = "".join(c["text"] for p in pdf.pages for c in p.chars)
    for value in values:
        assert value not in text and value not in chars
    assert "<PL_PESEL>" not in text and "PL_PESEL" not in text  # bez etykiet na polach
    assert "budzetu miasta" in text  # reszta strony nadal przeszukiwalna
    assert OFFICER in text  # przypis UDIP


def test_text_pdf_blackout_handler_has_no_labels(tmp_path: Path) -> None:
    src = make_text_pdf(tmp_path / "a.pdf")
    handler = handler_for(src)
    seg = handler.extract(src)[0]
    out = tmp_path / "b.pdf"
    handler.write_spans(src, out, {}, {"p0": _spans(seg.text)}, blackout=True)
    text = handler.all_text(out)
    assert PESEL not in text and "Kowalski" not in text and "<PERSON>" not in text


@needs_ocr
def test_scan_pdf_blackout_ocr_layer_has_no_pii(tmp_path: Path) -> None:
    src = make_scan_pdf(tmp_path / "skan.pdf", tmp_path)
    handler = handler_for(src)
    seg = handler.extract(src)[0]
    out = tmp_path / "wynik.pdf"
    handler.write_spans(src, out, {}, {"p0": _spans(seg.text)}, blackout=True)
    text = handler.all_text(out)
    assert PESEL not in text and "Kowalski" not in text
    assert "Wnioskodawca" in text


@needs_ocr
def test_image_blackout_painted(tmp_path: Path) -> None:
    src = make_scan_image(tmp_path / "zdjecie.png")
    handler = handler_for(src)
    seg = handler.extract(src)[0]
    out = tmp_path / "wynik.png"
    handler.write_spans(src, out, {}, {"f0": _spans(seg.text)}, blackout=True)
    assert PESEL not in handler.all_text(out)


# --- TXT, CSV -----------------------------------------------------------------------------
@pytest.mark.parametrize("ext", [".txt", ".csv"])
def test_text_formats_blackout(ready_client: TestClient, tmp_path: Path, ext: str) -> None:
    src = tmp_path / f"dane{ext}"
    body = f"Opis;PESEL\nKlient;{PESEL}\n" if ext == ".csv" else f"Klient PESEL {PESEL}.\n"
    src.write_text(body, encoding="utf-8")
    item = _analyzed(ready_client, src)
    _, data = _export(ready_client, item)
    text = data.decode("utf-8")
    assert PESEL not in text and NBSP * len(PESEL) in text
    assert "\u2588" not in text and MARK not in text


# --- Paczka Legislatora i wsadowo ---------------------------------------------------------
def test_legislator_package_blackout(ready_client: TestClient, tmp_path: Path) -> None:
    from test_notes_zip import make_legislator_package

    src = make_legislator_package(tmp_path / "Zarzadzenie.zipx", tmp_path)
    item = _analyzed(ready_client, src)
    values = _detected(ready_client, item)
    assert PESEL in values
    _, data = _export(ready_client, item, note={"udip": True, "person": OFFICER})
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        assert zf.namelist() == ["akt.docx"]
        inner = zf.read("akt.docx")
    xml = _package_xml(inner)
    for value in values:
        assert value not in xml
    assert _shaded(inner) and OFFICER in xml


def test_batch_blackout(ready_client: TestClient, tmp_path: Path) -> None:
    src = make_contract(tmp_path / "umowa.docx")
    up = ready_client.post(
        "/api/documents/upload", files={"files": (src.name, src.read_bytes())}
    ).json()
    pid = ready_client.get("/api/profiles").json()[0]["id"]
    job = ready_client.post(
        "/api/batch",
        json={"profile_id": pid, "item_ids": [up[0]["id"]], "masking": BLACKOUT},
    ).json()
    done = _wait_job(ready_client, job)
    assert done["status"] == "done", done
    zip_data = ready_client.get(f"/api/batch/{done['result']['batch']}/download").content
    with zipfile.ZipFile(io.BytesIO(zip_data)) as zf:
        exported = zf.read("umowa_zanonimizowany.docx")
    xml = _package_xml(exported)
    assert PESEL not in xml and EMAIL not in xml and _shaded(exported)
    entry = next(
        e for e in ready_client.get("/api/audit").json()["entries"] if e["operation"] == "batch"
    )
    assert entry["mode"] == "blackout"

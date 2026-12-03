"""Deanonimizacja plików: DOCX/XLSX odszyfrowane na miejscu, PDF przez plik szyfrogramu."""

from __future__ import annotations

import io
from pathlib import Path

import docx
import openpyxl
import pdfplumber
from fastapi.testclient import TestClient
from test_images_reversible import KEY, _analyze_with, _profile, _upload
from test_images_screen import analyzer as analyzer  # noqa: F401 – silnik z rozpoznawaczem osoby
from test_pdf_images import NAME, PESEL, make_scan_pdf, make_text_pdf, needs_ocr

OPERATORS = {"PL_PESEL": "encrypt", "PERSON": "replace"}


def _export(
    client: TestClient, path: Path, out_dir: Path, note: bool = False
) -> tuple[Path, str | None]:
    """Eksport z szyfrowaniem PESEL (odwracalne) i zastąpieniem osoby (nieodwracalne)."""
    item_id = _upload(client, path)
    _analyze_with(client, item_id, _profile(client, OPERATORS))
    body: dict[str, object] = {"encryption_key": KEY, "target_dir": str(out_dir)}
    if note:
        body["note"] = {"udip": True, "person": "Anna Urzędnik"}
    resp = client.post(f"/api/documents/{item_id}/export", json=body)
    assert resp.status_code == 200, resp.text
    info = resp.json()["export"]
    assert info["original_unchanged"] is True and info["leaked_values"] == 0
    return out_dir / info["filename"], info["key_file"]


def _restore(
    client: TestClient,
    path: Path,
    key: str = KEY,
    sidecar: Path | None = None,
    target_dir: Path | None = None,
):  # type: ignore[no-untyped-def]
    files = {"file": (path.name, path.read_bytes(), "application/octet-stream")}
    if sidecar is not None:
        files["data"] = (sidecar.name, sidecar.read_bytes(), "application/json")
    data = {"key": key}
    if target_dir is not None:
        data["target_dir"] = str(target_dir)
    return client.post("/api/deanonymize/file", files=files, data=data)


def _docx_text(data: bytes) -> str:
    document = docx.Document(io.BytesIO(data))
    cells = [c.text for t in document.tables for row in t.rows for c in row.cells]
    return "\n".join([p.text for p in document.paragraphs] + cells)


def _pdf_text(data: bytes) -> str:
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        return "\n".join(page.extract_text() or "" for page in pdf.pages)


def test_docx_decrypted_in_place_with_formatting(ready_client: TestClient, tmp_path: Path) -> None:
    src = tmp_path / "wniosek.docx"
    document = docx.Document()
    paragraph = document.add_paragraph("Wnioskodawca: ")
    paragraph.add_run(NAME).bold = True
    paragraph.add_run(f", PESEL {PESEL}.")
    document.add_table(rows=1, cols=1).cell(0, 0).text = f"PESEL {PESEL}"
    document.save(str(src))
    out = tmp_path / "eksport"
    out.mkdir()
    exported, key_file = _export(ready_client, src, out)
    assert key_file is None  # DOCX nie potrzebuje pliku szyfrogramu
    assert PESEL not in _docx_text(exported.read_bytes())

    bad = _restore(ready_client, exported, key="x" * 16)
    assert bad.status_code == 422 and "klucz" in bad.json()["detail"].lower()
    plain = _restore(ready_client, src)
    assert plain.status_code == 422 and "nie znaleziono" in plain.json()["detail"]

    ok = _restore(ready_client, exported)
    assert ok.status_code == 200, ok.text
    assert ok.headers["x-restored-count"] == "2"
    assert 'filename="wniosek_odszyfrowany.docx"' in ok.headers["content-disposition"]
    text = _docx_text(ok.content)
    assert text.count(PESEL) == 2
    assert NAME not in text  # zastąpione nieodwracalnie
    restored = docx.Document(io.BytesIO(ok.content))
    assert any(r.bold for r in restored.paragraphs[0].runs)  # formatowanie zachowane

    folder = tmp_path / "odszyfrowane"
    folder.mkdir()
    saved = _restore(ready_client, exported, target_dir=folder)
    assert saved.status_code == 200, saved.text
    assert saved.json() == {
        "filename": "wniosek_odszyfrowany.docx",
        "saved_to": str(folder / "wniosek_odszyfrowany.docx"),
        "restored": 2,
    }
    assert sorted(p.name for p in folder.iterdir()) == ["wniosek_odszyfrowany.docx"]
    # pliki pośrednie usunięte z katalogu roboczego
    assert not list((tmp_path / "robocze").glob("odszyfrowanie-*"))

    entries = ready_client.get("/api/audit").json()["entries"]
    assert any(
        e["operation"] == "deanonymize_file" and e["counts"] == {"ENCRYPTED": 2} for e in entries
    )


def test_xlsx_decrypted_in_place(ready_client: TestClient, tmp_path: Path) -> None:
    src = tmp_path / "lista.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Osoba", "PESEL", "Kwota"])
    ws.append([NAME, PESEL, 120])
    wb.save(src)
    out = tmp_path / "eksport"
    out.mkdir()
    exported, _ = _export(ready_client, src, out)

    ok = _restore(ready_client, exported)
    assert ok.status_code == 200, ok.text
    sheet = openpyxl.load_workbook(io.BytesIO(ok.content)).active
    assert sheet["B2"].value == PESEL
    assert sheet["A2"].value != NAME
    assert sheet["C2"].value == 120


def test_pdf_restored_from_sidecar(ready_client: TestClient, tmp_path: Path) -> None:
    src = make_text_pdf(tmp_path / "wniosek.pdf")
    out = tmp_path / "eksport"
    out.mkdir()
    exported, key_file = _export(ready_client, src, out, note=True)
    assert key_file == "wniosek_zanonimizowany_szyfrogram.json"
    sidecar = out / key_file
    assert sorted(p.name for p in out.iterdir()) == sorted([exported.name, key_file])
    exported_text = _pdf_text(exported.read_bytes())
    assert PESEL not in exported_text and NAME not in exported_text
    assert "Anna Urzędnik" in exported_text  # przypis jest w pliku związanym z szyfrogramem
    assert b"%PDF" not in sidecar.read_bytes()

    missing = _restore(ready_client, exported)
    assert missing.status_code == 422 and "szyfrogram" in missing.json()["detail"]
    bad = _restore(ready_client, exported, key="x" * 16, sidecar=sidecar)
    assert bad.status_code == 422 and "klucz" in bad.json()["detail"].lower()
    other = _restore(ready_client, src, sidecar=sidecar)
    assert other.status_code == 422 and "nie pasuje" in other.json()["detail"]

    ok = _restore(ready_client, exported, sidecar=sidecar)
    assert ok.status_code == 200, ok.text
    assert ok.headers["x-restored-count"] == "1"
    assert 'filename="wniosek_odszyfrowany.pdf"' in ok.headers["content-disposition"]
    text = _pdf_text(ok.content)
    assert PESEL in text  # przywrócony i przeszukiwalny
    assert NAME not in text  # zakryty nieodwracalnie
    assert "budzetu miasta" in text
    with pdfplumber.open(io.BytesIO(ok.content)) as pdf:
        assert not any(pdf.metadata.get(k) for k in ("Author", "Title"))


def test_pdf_without_encrypt_operator_has_no_sidecar(
    ready_client: TestClient, tmp_path: Path
) -> None:
    item_id = _upload(ready_client, make_text_pdf(tmp_path / "pismo.pdf"))
    _analyze_with(ready_client, item_id, _profile(ready_client, {"PL_PESEL": "redact"}))
    resp = ready_client.post(f"/api/documents/{item_id}/export", json={"encryption_key": KEY})
    assert resp.json()["export"]["key_file"] is None


def test_unsupported_file(ready_client: TestClient, tmp_path: Path) -> None:
    path = tmp_path / "notatka.odt"
    path.write_bytes(b"x")
    assert _restore(ready_client, path).status_code == 415


@needs_ocr
def test_scanned_pdf_restored_from_sidecar(ready_client: TestClient, tmp_path: Path) -> None:
    """Skan: PESEL zaszyfrowany wraca (z warstwą OCR), osoba zostaje zakryta."""
    src = make_scan_pdf(tmp_path / "skan.pdf", tmp_path)
    out = tmp_path / "eksport"
    out.mkdir()
    exported, key_file = _export(ready_client, src, out)
    assert key_file is not None
    assert PESEL not in _pdf_text(exported.read_bytes()).replace(" ", "")
    ok = _restore(ready_client, exported, sidecar=out / key_file)
    assert ok.status_code == 200, ok.text
    text = _pdf_text(ok.content)
    assert PESEL in text.replace(" ", "")
    assert "Kowalski" not in text

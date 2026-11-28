"""Przypis o wyłączeniu jawności (art. 8 ust. 5 UDIP) i archiwa ZIP/ZIPX."""

import csv
import io
import time
import zipfile
from pathlib import Path

import docx
import openpyxl
import pytest
from fastapi.testclient import TestClient
from tests_helpers import make_contract

from app.documents.base import UnsupportedFormatError
from app.documents.footnote import NoteError, NoteOptions, render_note
from app.documents.registry import handler_for
from app.workspace.files import sha256_of

PESEL = "44051401359"
OFFICER = "Anna Urzędnik"


def _wait_job(client: TestClient, job: dict) -> dict:  # type: ignore[type-arg]
    for _ in range(500):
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


# --- treść przypisu -------------------------------------------------------------------
def test_render_note_udip_and_custom() -> None:
    lines = render_note(
        NoteOptions(udip=True, person="  Anna   Urzędnik ", custom_text="Art. 24i ust. 1\n\n")
    )
    assert lines[0] == (
        "Wyłączenia jawności dokonał(a): Anna Urzędnik. Podstawa prawna: art. 5 ust. 2 ustawy "
        "z dnia 6 września 2001 r. o dostępie do informacji publicznej (Dz. U. z 2022 r. "
        "poz. 902) – prywatność osoby fizycznej."
    )
    assert lines[1:] == ["Art. 24i ust. 1"]
    business = render_note(NoteOptions(udip=True, person="A B", basis="business"))
    assert "tajemnica przedsiębiorcy" in business[0]
    statutory = render_note(
        NoteOptions(udip=True, person="A B", basis="statutory", secret_name="tajemnica skarbowa")
    )
    assert "art. 5 ust. 1" in statutory[0] and "tajemnica skarbowa" in statutory[0]
    assert render_note(NoteOptions()) == [] and render_note(None) == []
    with pytest.raises(NoteError):
        render_note(NoteOptions(udip=True, person=" "))


@pytest.mark.parametrize("ext", [".docx", ".xlsx", ".txt"])
def test_append_note_in_file(tmp_path: Path, ext: str) -> None:
    path = tmp_path / f"a{ext}"
    if ext == ".docx":
        make_contract(path)
    elif ext == ".xlsx":
        wb = openpyxl.Workbook()
        wb.active["A1"] = "x"
        wb.save(path)
    else:
        path.write_bytes("Zażółć\r\nma kota\r\n".encode("cp1250"))
    lines = ["Wyłączenia jawności dokonał(a): Anna Urzędnik.", "Przypis własny"]
    handler = handler_for(path)
    assert handler.append_note(path, lines) is True
    text = handler.all_text(path)
    assert all(line in text for line in lines)
    if ext == ".xlsx":
        assert "Wyłączenie jawności" in openpyxl.load_workbook(path).sheetnames
    if ext == ".txt":
        assert path.read_bytes().endswith("Przypis własny\r\n".encode("cp1250"))


def test_export_with_note_docx(ready_client: TestClient, tmp_path: Path) -> None:
    item = _analyzed(ready_client, make_contract(tmp_path / "umowa.docx"))
    note = {"udip": True, "person": OFFICER, "custom_text": "Oświadczenie majątkowe: art. 24i"}
    body = ready_client.post(f"/api/documents/{item['id']}/export", json={"note": note}).json()
    exp = body["export"]
    assert exp["note_added"] is True and exp["note_file"] is None
    assert exp["leaked_values"] == 0 and exp["note_values"] == 0
    content = ready_client.get(body["download_url"]).content
    paragraphs = [p.text for p in docx.Document(io.BytesIO(content)).paragraphs]
    assert paragraphs[-2].startswith(f"Wyłączenia jawności dokonał(a): {OFFICER}.")
    assert paragraphs[-1] == "Oświadczenie majątkowe: art. 24i"
    assert PESEL not in "\n".join(paragraphs)


def test_export_note_requires_person(ready_client: TestClient, tmp_path: Path) -> None:
    item = _analyzed(ready_client, make_contract(tmp_path / "umowa.docx"))
    resp = ready_client.post(f"/api/documents/{item['id']}/export", json={"note": {"udip": True}})
    assert resp.status_code == 422
    assert "imię i nazwisko" in resp.json()["detail"]


def test_csv_note_goes_to_separate_file(ready_client: TestClient, tmp_path: Path) -> None:
    src = tmp_path / "lista.csv"
    src.write_text(f"imie;pesel\nJan;{PESEL}\n", encoding="utf-8")
    item = _analyzed(ready_client, src)
    out = tmp_path / "wyniki"
    out.mkdir()
    body = ready_client.post(
        f"/api/documents/{item['id']}/export",
        json={"note": {"udip": True, "person": OFFICER}},
    ).json()
    exp = body["export"]
    assert exp["note_file"] == "lista_wylaczenie_jawnosci.txt"
    rows = list(csv.reader(io.StringIO(ready_client.get(body["download_url"]).text), delimiter=";"))
    assert len(rows) == 2  # struktura CSV nienaruszona
    note = ready_client.get(f"/api/documents/{item['id']}/exports/{exp['note_file']}")
    assert OFFICER in note.content.decode("utf-8-sig")


def test_note_values_warns_when_note_repeats_anonymized_value(
    ready_client: TestClient, tmp_path: Path
) -> None:
    item = _analyzed(ready_client, make_contract(tmp_path / "umowa.docx"))
    body = ready_client.post(
        f"/api/documents/{item['id']}/export",
        json={"note": {"custom_text": f"Dotyczy PESEL {PESEL}"}},
    ).json()
    assert body["export"]["note_values"] == 1
    assert body["export"]["leaked_values"] == 0  # przypis liczony osobno


def test_note_preferences_and_saved_footnotes(ready_client: TestClient) -> None:
    assert ready_client.get("/api/preferences/note").json()["udip"] is False
    prefs = {"udip": True, "person": OFFICER, "basis": "business"}
    assert ready_client.put("/api/preferences/note", json=prefs).status_code == 200
    got = ready_client.get("/api/preferences/note").json()
    assert got["person"] == OFFICER and got["basis"] == "business"

    created = ready_client.post(
        "/api/footnotes", json={"name": "Oświadczenia majątkowe", "text": "Art. 24i ust. 1"}
    )
    assert created.status_code == 201
    dup = ready_client.post("/api/footnotes", json={"name": "Oświadczenia majątkowe", "text": "x"})
    assert dup.status_code == 409
    assert [f["name"] for f in ready_client.get("/api/footnotes").json()] == [
        "Oświadczenia majątkowe"
    ]
    assert ready_client.delete(f"/api/footnotes/{created.json()['id']}").status_code == 204
    assert ready_client.get("/api/footnotes").json() == []

    preview = ready_client.post("/api/notes/preview", json={"udip": True, "person": OFFICER})
    assert preview.json()["lines"][0].startswith("Wyłączenia jawności")


# --- archiwa ZIP/ZIPX -----------------------------------------------------------------
def make_archive(path: Path, tmp: Path, method: int = zipfile.ZIP_DEFLATED) -> Path:
    contract = make_contract(tmp / "c.docx")
    with zipfile.ZipFile(path, "w", method) as zf:
        zf.write(contract, "akta/umowa Jan Kowalski.docx")
        zf.writestr("akta/notatka.txt", f"Notatka.\n\nPESEL {PESEL}\n")
        zf.writestr("skan.pdf", b"%PDF-1.4 nieobslugiwany")
        zf.writestr("akta/", b"")
    return path


def test_zip_handler_segments_and_write(tmp_path: Path) -> None:
    src = make_archive(tmp_path / "paczka.zipx", tmp_path, zipfile.ZIP_LZMA)
    handler = handler_for(src)
    segments = handler.extract(src)
    locations = [s.location for s in segments]
    assert "akta/umowa Jan Kowalski.docx: nazwa pliku" in locations
    assert any(s.text.strip() == f"PESEL {PESEL}" for s in segments)
    assert any("skan.pdf" in w for w in handler.warnings(src))

    repl: dict[str, str] = {}
    for s in segments:
        new = s.text.replace(PESEL, "<PL_PESEL>").replace("Jan Kowalski", "<PERSON>")
        if new != s.text:
            repl[s.id] = new
    target = tmp_path / "wynik.zipx"
    handler.write(src, target, repl)
    with zipfile.ZipFile(target) as zf:
        names = zf.namelist()
        assert names == ["akta/umowa [PERSON].docx", "akta/notatka.txt"]  # bez PDF
        assert PESEL not in zf.read("akta/notatka.txt").decode()
    assert PESEL not in handler.all_text(target)
    assert "Jan Kowalski" not in handler.all_text(target)


def test_zip_unsupported_method_and_unsafe_paths(tmp_path: Path) -> None:
    src = make_archive(tmp_path / "a.zipx", tmp_path)
    data = bytearray(src.read_bytes())
    # Podmień metodę kompresji pierwszego pliku na PPMd (98) w nagłówkach lokalnym i centralnym.
    with zipfile.ZipFile(src) as zf:
        info = zf.infolist()[0]
    local = info.header_offset
    data[local + 8 : local + 10] = (98).to_bytes(2, "little")
    central = data.find(b"PK\x01\x02")
    data[central + 10 : central + 12] = (98).to_bytes(2, "little")
    bad = tmp_path / "ppmd.zipx"
    bad.write_bytes(bytes(data))
    with pytest.raises(UnsupportedFormatError, match="PPMd"):
        handler_for(bad).extract(bad)

    evil = tmp_path / "evil.zip"
    with zipfile.ZipFile(evil, "w") as zf:
        zf.writestr("../../poza.txt", f"PESEL {PESEL}")
        zf.writestr("ok.txt", "tekst")
    handler = handler_for(evil)
    assert [s.location for s in handler.extract(evil)] == [
        "ok.txt: nazwa pliku",
        "ok.txt: Akapit 1",
    ]
    assert any("niebezpiecznej" in w for w in handler.warnings(evil))


def test_zip_full_flow_with_note(ready_client: TestClient, tmp_path: Path) -> None:
    src = make_archive(tmp_path / "legislator.zipx", tmp_path)
    before = sha256_of(src)
    item = _analyzed(ready_client, src)
    full = ready_client.get(f"/api/documents/{item['id']}").json()
    assert any("skan.pdf" in w for w in full["warnings"])
    body = ready_client.post(
        f"/api/documents/{item['id']}/export",
        json={"note": {"udip": True, "person": OFFICER}},
    ).json()
    exp = body["export"]
    assert exp["filename"] == "legislator_zanonimizowany.zipx"
    assert exp["leaked_values"] == 0 and exp["original_unchanged"] is True
    with zipfile.ZipFile(io.BytesIO(ready_client.get(body["download_url"]).content)) as zf:
        txt = zf.read("akta/notatka.txt").decode()
        assert PESEL not in txt and OFFICER in txt
        doc_name = next(n for n in zf.namelist() if n.endswith(".docx"))
        paragraphs = [p.text for p in docx.Document(io.BytesIO(zf.read(doc_name))).paragraphs]
        assert OFFICER in paragraphs[-1]
    assert sha256_of(src) == before


def make_legislator_package(path: Path, tmp: Path) -> Path:
    """Paczka o budowie jak eksport z Legislatora (bez prawdziwych danych)."""
    content = make_contract(tmp / "legal.docx")
    akt = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<zarzadzenie xmlns="http://www.crd.gov.pl/xml/schematy/edap/2010/01/02" id="X">'
        f"<akapit>Wnioskodawca PESEL {PESEL}</akapit>"
        '<podpisy><podpis imie="Jan" nazwisko="Kowalski"/></podpisy>'
        '<Signature xmlns="http://www.w3.org/2000/09/xmldsig#"><SignatureValue>AAAA'
        "</SignatureValue></Signature></zarzadzenie>"
    )
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("akt.pdf", b"%PDF-1.4")
        zf.writestr("akt.xml", akt)
        zf.writestr(
            "metadane.xml", "<dokument><kontakt>jan.kowalski@example.com</kontakt></dokument>"
        )
        zf.write(content, "Content/LegalAct.dat")
        zf.writestr(
            "Properties/properties.xml",
            "<FileProperties><Creator>jkowal</Creator></FileProperties>",
        )
    return path


def test_legislator_package_exports_publication_documents(
    ready_client: TestClient, tmp_path: Path
) -> None:
    src = make_legislator_package(tmp_path / "Zarzadzenie.1.2026.zipx", tmp_path)
    item = _analyzed(ready_client, src)
    full = ready_client.get(f"/api/documents/{item['id']}").json()
    assert full["warnings"][0].startswith("Paczka z Legislatora")
    assert any("akt.pdf" in w for w in full["warnings"])
    assert {s["location"].split(":")[0] for s in full["segments"]} == {"akt.docx"}
    body = ready_client.post(
        f"/api/documents/{item['id']}/export", json={"note": {"udip": True, "person": OFFICER}}
    ).json()
    assert body["export"]["filename"] == "Zarzadzenie.1.2026_zanonimizowany.zip"
    with zipfile.ZipFile(io.BytesIO(ready_client.get(body["download_url"]).content)) as zf:
        assert zf.namelist() == ["akt.docx"]  # bez plików technicznych i podpisu
        doc = docx.Document(io.BytesIO(zf.read("akt.docx")))
        text = "\n".join(p.text for p in doc.paragraphs)
        assert PESEL not in text and OFFICER in text


def test_xml_handler_attributes_and_signature(tmp_path: Path) -> None:
    src = make_legislator_package(tmp_path / "p.zipx", tmp_path)
    with zipfile.ZipFile(src) as zf:
        (tmp_path / "akt.xml").write_bytes(zf.read("akt.xml"))
    path = tmp_path / "akt.xml"
    handler = handler_for(path)
    segments = handler.extract(path)
    assert [s.text for s in segments] == [f"Wnioskodawca PESEL {PESEL}", "Jan", "Kowalski"]
    assert handler.warnings(path) == [
        "Plik ma podpis elektroniczny. W eksporcie zostanie usunięty."
    ]
    repl = {segments[0].id: "Wnioskodawca PESEL <PL_PESEL>", segments[2].id: "<PERSON>"}
    out = tmp_path / "out.xml"
    handler.write(path, out, repl)
    text = out.read_text(encoding="utf-8")
    assert PESEL not in text and "Kowalski" not in text and "Signature" not in text
    assert 'nazwisko="&lt;PERSON&gt;"' in text

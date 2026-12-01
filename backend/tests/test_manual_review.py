"""Ręczna korekta wykryć: dodanie, usunięcie, zmiana typu i zakresu, cofnij, prostokąty,
frazy w profilu i w tabelach. Eksport DOCX/XLSX/PDF z ręcznymi zmianami, przypis,
klucz deanonimizacji i dziennik (kto, co, kiedy – bez wartości)."""

from __future__ import annotations

import io
import json
import time
from pathlib import Path
from typing import Any

import openpyxl
import pdfplumber
from fastapi.testclient import TestClient
from PIL import Image
from test_pdf_images import make_text_pdf
from test_review_selection import EMAIL, PESEL, _analyzed, _export_text, make_xlsx
from tests_helpers import make_contract

from app.documents.image_files import ImageHandler

KEY = "WmZq4t7w!z%C&F)J"


def _review(client: TestClient, item: dict, action: str, **body: Any) -> dict:  # type: ignore[type-arg]
    resp = client.put(f"/api/documents/{item['id']}/review", json={"action": action, **body})
    assert resp.status_code == 200, resp.text
    return resp.json()  # type: ignore[no-any-return]


def _segment(item: dict, text: str) -> dict:  # type: ignore[type-arg]
    return next(s for s in item["segments"] if text in s["text"])


def _manual(segment: dict, value: str, entity: str = "OTHER") -> dict:  # type: ignore[type-arg]
    start = segment["text"].index(value)
    return {
        "entity_type": entity,
        "start": start,
        "end": start + len(value),
        "score": 1.0,
        "manual": True,
    }


def _audit(client: TestClient) -> list[dict]:  # type: ignore[type-arg]
    return client.get("/api/audit").json()["entries"]  # type: ignore[no-any-return]


def test_add_remove_resize_change_type_and_undo_docx(
    ready_client: TestClient, tmp_path: Path
) -> None:
    item = _analyzed(ready_client, make_contract(tmp_path / "umowa.docx"))
    original = {s["id"]: s["detections"] for s in item["segments"]}
    title = _segment(item, "Umowa zlecenia")
    client_seg = _segment(item, PESEL)

    # dodanie ręczne (zastosowane do fragmentu „Umowa zlecenia”) i usunięcie PESEL
    added = _review(
        ready_client,
        item,
        "add",
        segments=[{"segment_id": title["id"], "detections": [_manual(title, "Umowa zlecenia")]}],
    )
    no_pesel = [d for d in client_seg["detections"] if d["entity_type"] != "PL_PESEL"]
    _review(
        ready_client,
        item,
        "remove",
        segments=[{"segment_id": client_seg["id"], "detections": no_pesel}],
    )
    out = _export_text(ready_client, item["id"], tmp_path)
    assert "Umowa zlecenia" not in out and "<OTHER>" in out
    assert PESEL in out  # usunięte wykrycie nie jest anonimizowane

    # zmiana zakresu (skrócenie do pierwszego słowa) i typu
    det = _segment(added, "Umowa")["detections"][0]
    resized = {**det, "end": det["start"] + len("Umowa"), "entity_type": "PERSON"}
    _review(
        ready_client,
        item,
        "resize",
        segments=[{"segment_id": title["id"], "detections": [resized]}],
    )
    out = _export_text(ready_client, item["id"], tmp_path)
    assert "<PERSON> zlecenia" in out

    # cofnij: interfejs wysyła poprzedni stan wszystkich zmienionych fragmentów
    item = _review(
        ready_client,
        item,
        "undo",
        segments=[{"segment_id": sid, "detections": dets} for sid, dets in original.items()],
    )
    assert not [d for s in item["segments"] for d in s["detections"] if d["manual"]]
    out = _export_text(ready_client, item["id"], tmp_path)
    assert PESEL not in out and "Umowa zlecenia" in out

    # dziennik: kto, co, kiedy i liczby wg typu; bez wartości
    entries = [e for e in _audit(ready_client) if e["operation"].startswith("manual_")]
    ops = [e["operation"] for e in reversed(entries)]
    assert ops == ["manual_add", "manual_remove", "manual_resize", "manual_undo"]
    assert entries[-1]["counts"] == {"OTHER": 1}
    assert entries[-2]["counts"] == {"PL_PESEL": 1}
    assert entries[-3]["counts"] == {"OTHER": 1, "PERSON": 1}
    assert all(e["filename"] == "umowa.docx" and e["user"] for e in entries)
    dump = json.dumps(entries, ensure_ascii=False)
    assert "Umowa" not in dump and PESEL not in dump
    log = ready_client.get(f"/api/documents/{item['id']}").json()["manual_log"]
    assert [e["action"] for e in log] == ["add", "remove", "resize", "undo"]
    assert set(log[0]) == {"at", "user", "action", "counts"}


def test_review_rejects_range_outside_segment(ready_client: TestClient, tmp_path: Path) -> None:
    item = _analyzed(ready_client, make_contract(tmp_path / "umowa.docx"))
    seg = item["segments"][0]
    bad = {"entity_type": "OTHER", "start": 0, "end": len(seg["text"]) + 5, "manual": True}
    resp = ready_client.put(
        f"/api/documents/{item['id']}/review",
        json={"action": "add", "segments": [{"segment_id": seg["id"], "detections": [bad]}]},
    )
    assert resp.status_code == 422


def test_apply_to_all_occurrences_in_xlsx(ready_client: TestClient, tmp_path: Path) -> None:
    src = make_xlsx(tmp_path / "lista.xlsx")
    item = _analyzed(ready_client, src)
    segments = [
        {"segment_id": s["id"], "detections": [*s["detections"], _manual(s, "e-mail")]}
        for s in item["segments"]
        if "e-mail" in s["text"]
    ]
    _review(ready_client, item, "add_all", segments=segments)
    out = _export_text(ready_client, item["id"], tmp_path)
    assert "e-mail" not in out and EMAIL not in out and PESEL not in out


def test_text_pdf_manual_detection_and_region(ready_client: TestClient, tmp_path: Path) -> None:
    item = _analyzed(ready_client, make_text_pdf(tmp_path / "wniosek.pdf"))
    pages = ready_client.get(f"/api/documents/{item['id']}/pages").json()
    assert len(pages) == 1 and pages[0]["segment_id"] == "p0"
    page = pages[0]
    seg = _segment(item, "budzetu")
    text = seg["text"]
    word = next(w for w in page["words"] if text[w["start"] : w["end"]] == "miasta")
    assert 0 < word["box"][0] < word["box"][2] <= 1

    png = ready_client.get(f"/api/documents/{item['id']}/pages/0/image")
    assert png.status_code == 200 and png.content.startswith(b"\x89PNG")
    assert png.headers["cache-control"] == "no-store"

    x0, y0, x1, y1 = word["box"]
    region = {"page": 0, "x0": x0, "y0": y0, "x1": x1, "y1": y1}
    _review(
        ready_client,
        item,
        "add",
        segments=[
            {"segment_id": seg["id"], "detections": [*seg["detections"], _manual(seg, "budzetu")]}
        ],
    )
    updated = _review(ready_client, item, "add_area", regions=[region])
    assert updated["regions"][0]["entity_type"] == "MANUAL_AREA"

    resp = ready_client.post(f"/api/documents/{item['id']}/export", json={})
    assert resp.status_code == 200, resp.text
    data = ready_client.get(resp.json()["download_url"]).content
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        out = "\n".join(p.extract_text() or "" for p in pdf.pages)
    assert "budzetu" not in out and "miasta" not in out  # ręczne wykrycie i prostokąt
    assert "Sprawa dotyczy" in out  # reszta strony zostaje przeszukiwalna
    areas = [e for e in _audit(ready_client) if e["operation"] == "manual_add_area"]
    assert areas and areas[0]["counts"] == {"MANUAL_AREA": 1}

    # usunięcie błędnej ramki
    cleared = _review(ready_client, item, "remove_area", regions=[])
    assert cleared["regions"] == []


def test_regions_only_for_pdf_and_images(ready_client: TestClient, tmp_path: Path) -> None:
    item = _analyzed(ready_client, make_contract(tmp_path / "umowa.docx"))
    assert ready_client.get(f"/api/documents/{item['id']}/pages").json() == []
    resp = ready_client.put(
        f"/api/documents/{item['id']}/review",
        json={"action": "add_area", "regions": [{"page": 0, "x0": 0, "y0": 0, "x1": 1, "y1": 1}]},
    )
    assert resp.status_code == 422
    bad = ready_client.put(
        f"/api/documents/{item['id']}/review",
        json={
            "action": "add_area",
            "regions": [{"page": 0, "x0": 0.5, "y0": 0, "x1": 0.4, "y1": 1}],
        },
    )
    assert bad.status_code == 422


def test_image_region_is_painted(tmp_path: Path) -> None:
    src = tmp_path / "zdjecie.png"
    Image.new("RGB", (200, 100), (255, 255, 255)).save(src)
    out = tmp_path / "wynik.png"
    ImageHandler().write_spans(src, out, {}, {}, {0: [(0.25, 0.2, 0.75, 0.8)]})
    with Image.open(out) as img:
        assert img.getpixel((100, 50)) == (0, 0, 0)  # wewnątrz prostokąta
        assert img.getpixel((10, 10)) == (255, 255, 255)  # poza nim


def test_manual_detection_with_note_and_encryption_key(
    ready_client: TestClient, tmp_path: Path
) -> None:
    profile = ready_client.post(
        "/api/profiles",
        json={"name": "Szyfrowanie", "default_operator": {"type": "encrypt", "params": {}}},
    ).json()
    src = make_contract(tmp_path / "umowa.docx")
    up = ready_client.post("/api/documents/upload", files={"files": (src.name, src.read_bytes())})
    item_id = up.json()[0]["id"]
    job = ready_client.post(f"/api/documents/{item_id}/analyze", json={"profile_id": profile["id"]})
    for _ in range(500):
        if ready_client.get(f"/api/jobs/{job.json()['id']}").json()["status"] == "done":
            break
        time.sleep(0.01)
    item = ready_client.get(f"/api/documents/{item_id}").json()
    title = _segment(item, "Umowa zlecenia")
    _review(
        ready_client,
        item,
        "add",
        segments=[{"segment_id": title["id"], "detections": [_manual(title, "zlecenia")]}],
    )
    resp = ready_client.post(
        f"/api/documents/{item_id}/export",
        json={"encryption_key": KEY, "note": {"udip": True, "person": "Anna Urzędnik"}},
    )
    assert resp.status_code == 200, resp.text
    info = resp.json()["export"]
    assert info["note_added"] and info["note_values"] == 0 and info["leaked_values"] == 0
    out = tmp_path / "wynik.docx"
    out.write_bytes(ready_client.get(resp.json()["download_url"]).content)
    import docx

    first = docx.Document(str(out)).paragraphs[0].text
    assert "zlecenia" not in first
    back = ready_client.post("/api/deanonymize", json={"text": first, "key": KEY}).json()
    assert back["text"] == "Umowa zlecenia"  # ręczne wykrycie odwracalne kluczem


def test_trash_undo_redo_reach_export_note_key_and_log(
    ready_client: TestClient, tmp_path: Path
) -> None:
    """Kosz w tabeli wysyła „remove”, Cofnij/Ponów – poprzedni lub następny stan fragmentu.
    Stan po Ponów trafia do eksportu, przypisu, klucza deanonimizacji i dziennika."""
    profile = ready_client.post(
        "/api/profiles",
        json={"name": "Szyfr kosz", "default_operator": {"type": "encrypt", "params": {}}},
    ).json()
    src = make_contract(tmp_path / "umowa.docx")
    up = ready_client.post("/api/documents/upload", files={"files": (src.name, src.read_bytes())})
    item_id = up.json()[0]["id"]
    job = ready_client.post(f"/api/documents/{item_id}/analyze", json={"profile_id": profile["id"]})
    for _ in range(500):
        if ready_client.get(f"/api/jobs/{job.json()['id']}").json()["status"] == "done":
            break
        time.sleep(0.01)
    item = ready_client.get(f"/api/documents/{item_id}").json()
    seg = _segment(item, PESEL)
    before = seg["detections"]
    after = [d for d in before if d["entity_type"] != "PL_PESEL"]
    assert len(after) < len(before)

    def put(action: str, dets: list[dict]) -> dict:  # type: ignore[type-arg]
        return _review(
            ready_client, item, action, segments=[{"segment_id": seg["id"], "detections": dets}]
        )

    put("remove", after)  # kosz w tabeli
    undone = put("undo", before)
    assert _segment(undone, PESEL)["detections"] == before
    redone = put("redo", after)
    assert _segment(redone, PESEL)["detections"] == after

    resp = ready_client.post(
        f"/api/documents/{item_id}/export",
        json={"encryption_key": KEY, "note": {"udip": True, "person": "Anna Urzędnik"}},
    )
    assert resp.status_code == 200, resp.text
    info = resp.json()["export"]
    assert info["note_added"] and info["note_values"] == 0 and info["leaked_values"] == 0
    out = tmp_path / "wynik.docx"
    out.write_bytes(ready_client.get(resp.json()["download_url"]).content)
    import docx

    paragraphs = [p.text for p in docx.Document(str(out)).paragraphs]
    client_line = next(p for p in paragraphs if p.startswith("Klient"))
    assert PESEL in client_line  # usunięte koszem (po Ponów) – nie anonimizowane
    assert EMAIL not in client_line
    assert any("Anna Urzędnik" in p for p in paragraphs)  # przypis
    back = ready_client.post("/api/deanonymize", json={"text": client_line, "key": KEY}).json()
    assert EMAIL in back["text"]

    entries = [e for e in _audit(ready_client) if e["operation"].startswith("manual_")]
    assert [e["operation"] for e in reversed(entries)][-3:] == [
        "manual_remove",
        "manual_undo",
        "manual_redo",
    ]
    assert PESEL not in json.dumps(entries)
    log = ready_client.get(f"/api/documents/{item_id}").json()["manual_log"]
    assert [e["action"] for e in log][-3:] == ["remove", "undo", "redo"]


def test_profile_phrases_from_context_menu(ready_client: TestClient) -> None:
    profiles = ready_client.get("/api/profiles").json()
    builtin = next(p for p in profiles if p["builtin"])
    resp = ready_client.post(
        f"/api/profiles/{builtin['id']}/phrases", json={"list": "allow", "phrase": "Urząd"}
    )
    assert resp.status_code == 409  # profil wbudowany: tylko do odczytu

    own = ready_client.post("/api/profiles", json={"name": "Kadry"}).json()
    url = f"/api/profiles/{own['id']}/phrases"
    assert (
        ready_client.post(url, json={"list": "allow", "phrase": " Urząd Gminy "}).status_code == 200
    )
    assert ready_client.post(url, json={"list": "deny", "phrase": "jkowalski"}).status_code == 200
    again = ready_client.post(url, json={"list": "deny", "phrase": "jkowalski"}).json()
    assert again["allow_list"] == ["Urząd Gminy"] and again["deny_list"] == ["jkowalski"]
    conflict = ready_client.post(url, json={"list": "allow", "phrase": "jkowalski"})
    assert conflict.status_code == 409

    entries = [e for e in _audit(ready_client) if e["operation"] == "manual_profile_phrase"]
    assert [e["counts"] for e in entries] == [{"DENY_LIST": 1}, {"ALLOW_LIST": 1}]
    assert "jkowalski" not in json.dumps(entries)

    # fraza „zawsze anonimizuj” działa w analizie
    found = ready_client.post(
        "/api/text/analyze", json={"text": "Login jkowalski w systemie.", "profile_id": own["id"]}
    ).json()["detections"]
    assert [d["text"] for d in found if d["entity_type"] == "DENY_LIST"] == ["jkowalski"]


def test_text_manual_changes_are_logged_without_values(ready_client: TestClient) -> None:
    resp = ready_client.post(
        "/api/text/manual", json={"action": "add", "entity_types": ["PERSON", "PERSON"]}
    )
    assert resp.status_code == 204
    entry = _audit(ready_client)[0]
    assert entry["operation"] == "manual_add" and entry["counts"] == {"PERSON": 2}
    bad = ready_client.post("/api/text/manual", json={"action": "hack", "entity_types": []})
    assert bad.status_code == 422


def test_table_phrases_preview_export_and_log(ready_client: TestClient, tmp_path: Path) -> None:
    src = tmp_path / "lista.csv"
    src.write_text(
        "Imię i nazwisko;Uwagi\nJan Kowalski;kontakt przez jkowalski\nAnna Nowak;brak\n",
        encoding="utf-8",
    )
    item = ready_client.post(
        "/api/documents/upload", files={"files": (src.name, src.read_bytes())}
    ).json()[0]
    pid = ready_client.get("/api/profiles").json()[0]["id"]
    job = ready_client.post(f"/api/tables/{item['id']}/analyze", json={"profile_id": pid}).json()
    for _ in range(500):
        if ready_client.get(f"/api/jobs/{job['id']}").json()["status"] == "done":
            break
        time.sleep(0.01)
    phrases = [{"text": "jkowalski", "entity": "USER_LOGIN"}]
    saved = ready_client.put(
        f"/api/tables/{item['id']}/phrases", json={"action": "add_all", "phrases": phrases}
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["state"]["phrases"][0]["text"] == "jkowalski"

    prev = ready_client.post(
        f"/api/tables/{item['id']}/preview", json={"rules": [], "phrases": phrases}
    ).json()
    assert prev["tables"][0]["rows"][0][1] == "kontakt przez <USER_LOGIN>"

    rules = [
        {"table": 0, "column": 0, "entity": "PERSON", "operator": {"type": "replace", "params": {}}}
    ]
    resp = ready_client.post(f"/api/tables/{item['id']}/export", json={"rules": rules})
    assert resp.status_code == 200, resp.text
    assert resp.json()["export"]["leaked_values"] == 0
    out = ready_client.get(resp.json()["download_url"]).content.decode("utf-8-sig")
    assert "jkowalski" not in out and "<USER_LOGIN>" in out and "Jan Kowalski" not in out

    entry = next(e for e in _audit(ready_client) if e["operation"] == "manual_add_all")
    assert entry["counts"] == {"USER_LOGIN": 1} and entry["filename"] == "lista.csv"


def test_xlsx_table_phrase_in_export(tmp_path: Path) -> None:
    from app.tables import service
    from app.tables.models import PhraseRule

    src = tmp_path / "t.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Kolumna"])
    ws.append(["Firma Example i Example2"])
    wb.save(src)
    out = tmp_path / "o.xlsx"
    protected = service.write_tables(
        src, out, [], None, [PhraseRule(text="Example", entity="ORGANIZATION")]
    )
    assert protected == {"Example"}
    value = openpyxl.load_workbook(out).active["A2"].value
    assert value == "Firma <ORGANIZATION> i Example2"  # całe słowa, „Example2” zostaje

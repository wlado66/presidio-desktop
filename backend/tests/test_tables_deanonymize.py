import io
import time
from pathlib import Path

import openpyxl
import pytest
from fastapi.testclient import TestClient

from app.deanonymize.service import DeanonymizeError, deanonymize
from app.profiles.schemas import OperatorConfig, ProfileData
from app.tables import service
from app.tables.models import ColumnRule
from app.text.service import Detection
from app.text.service import anonymize as anonymize_text

PESELS = ["44051401359", "02070803628", "92071314764"]
KEY = "WmZq4t7w!z%C&F)J"


def _wait_job(client: TestClient, job: dict) -> dict:  # type: ignore[type-arg]
    for _ in range(1000):
        job = client.get(f"/api/jobs/{job['id']}").json()
        if job["status"] in ("done", "error"):
            return job
        time.sleep(0.01)
    raise AssertionError("zadanie nie skończyło się")


def _xlsx(path: Path) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Lista"
    ws.append(["Lp.", "Nazwisko", "PESEL", "E-mail", "Uwagi"])
    names = ["Kowalski", "Nowak", "Wiśniewska"]
    for i, (name, pesel) in enumerate(zip(names, PESELS, strict=True), start=1):
        ws.append([i, name, int(pesel), f"osoba{i}@example.com", "bez uwag"])
    ws["B2"].font = openpyxl.styles.Font(bold=True)
    ws["C3"].comment = openpyxl.comments.Comment("PESEL 02070803628", "Jan")
    wb.properties.creator = "Jan Kowalski"
    wb.save(path)
    return path


def _csv(path: Path) -> Path:
    rows = ["Imię i nazwisko;PESEL;Miasto"]
    rows += [f"Osoba {i};{p};Kraków" for i, p in enumerate(PESELS)]
    path.write_text("\r\n".join(rows) + "\r\n", encoding="cp1250")
    return path


def test_analyze_detects_columns_by_values_and_header(analyzer, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    table = service.read_tables(_xlsx(tmp_path / "lista.xlsx"))[0]
    assert table.header == ["Lp.", "Nazwisko", "PESEL", "E-mail", "Uwagi"]
    assert table.rows[0][2] == PESELS[0]  # liczba w Excelu jako tekst
    info = service.analyze_table(analyzer, table, ProfileData(name="t"))
    by_name = {c.name: c for c in info.columns}
    assert by_name["PESEL"].entity == "PL_PESEL" and by_name["PESEL"].source == "values"
    assert by_name["E-mail"].entity == "EMAIL_ADDRESS"
    assert by_name["Nazwisko"].entity == "PERSON" and by_name["Nazwisko"].source == "header"
    assert by_name["Uwagi"].entity is None and by_name["Lp."].entity is None
    assert by_name["Lp."].source == "header"  # nagłówek danych jawnych
    rules = service.default_rules([info], ProfileData(name="t"))
    assert {r.column for r in rules} == {1, 2, 3}


def test_public_header_suppresses_detection(analyzer, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    path = tmp_path / "s.csv"
    path.write_text("Znak sprawy;Adres e-mail\nosoba@example.com;a@example.com\n", encoding="utf-8")
    info = service.analyze_table(analyzer, service.read_tables(path)[0], ProfileData(name="t"))
    assert [c.entity for c in info.columns] == [None, "EMAIL_ADDRESS"]


def test_profile_entities_limit_header_hints(analyzer, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    table = service.read_tables(_xlsx(tmp_path / "lista.xlsx"))[0]
    profile = ProfileData(name="t", entities=["PL_PESEL"])
    info = service.analyze_table(analyzer, table, profile)
    assert [c.name for c in info.columns if c.entity] == ["PESEL"]


def test_column_operators_and_formatting_kept(tmp_path: Path) -> None:
    src = _xlsx(tmp_path / "lista.xlsx")
    rules = [
        ColumnRule(table=0, column=1, entity="PERSON", operator=OperatorConfig(type="replace")),
        ColumnRule(
            table=0,
            column=2,
            entity="PL_PESEL",
            operator=OperatorConfig(
                type="mask", params={"masking_char": "*", "chars_to_mask": 7, "from_end": True}
            ),
        ),
        ColumnRule(
            table=0,
            column=3,
            entity="EMAIL_ADDRESS",
            operator=OperatorConfig(type="hash", params={"hash_type": "sha256"}),
        ),
    ]
    out = tmp_path / "wynik.xlsx"
    protected = service.write_tables(src, out, rules, None)
    assert "Kowalski" in protected and PESELS[0] in protected

    wb = openpyxl.load_workbook(out)
    ws = wb["Lista"]
    assert [c.value for c in ws[1]] == ["Lp.", "Nazwisko", "PESEL", "E-mail", "Uwagi"]
    assert ws["B2"].value == "<PERSON>"
    assert ws["B2"].font.bold  # formatowanie zachowane
    assert ws["C2"].value == "4405*******"
    assert len(ws["D2"].value) == 64 and "@" not in ws["D2"].value
    assert ws["A2"].value == 1 and ws["E2"].value == "bez uwag"  # kolumny bez reguły bez zmian
    assert ws["C3"].comment is None  # komentarze usunięte
    assert wb.properties.creator in (None, "openpyxl")  # autor usunięty


def test_replace_uses_entity_label(tmp_path: Path) -> None:
    src = _csv(tmp_path / "lista.csv")
    rules = [ColumnRule(table=0, column=1, entity="PL_PESEL", operator=OperatorConfig())]
    out = tmp_path / "wynik.csv"
    service.write_tables(src, out, rules, None)
    text = out.read_text(encoding="cp1250")
    assert all(p not in text for p in PESELS)
    assert "Osoba 0;<PL_PESEL>;Kraków" in text  # separator i kodowanie zachowane


def test_invalid_rules_rejected(tmp_path: Path) -> None:
    src = _csv(tmp_path / "lista.csv")
    with pytest.raises(service.TableError):
        service.write_tables(
            src, tmp_path / "x.csv", [ColumnRule(table=0, column=9, entity="X")], None
        )
    with pytest.raises(service.TableError):
        service.write_tables(
            src,
            tmp_path / "y.csv",
            [ColumnRule(table=0, column=1, entity="X", operator=OperatorConfig(type="encrypt"))],
            None,
        )


def test_tables_api_flow(ready_client: TestClient, tmp_path: Path) -> None:
    src = _xlsx(tmp_path / "lista.xlsx")
    item = ready_client.post(
        "/api/documents/upload", files={"files": (src.name, src.read_bytes())}
    ).json()[0]
    profile_id = ready_client.get("/api/profiles").json()[0]["id"]
    job = ready_client.post(
        f"/api/tables/{item['id']}/analyze", json={"profile_id": profile_id}
    ).json()
    done = _wait_job(ready_client, job)
    assert done["status"] == "done", done
    assert PESELS[0] not in str(done["result"])  # wynik zadania (w bazie) bez wartości

    view = ready_client.get(f"/api/tables/{item['id']}").json()
    state = view["state"]
    assert state["tables"][0]["preview"][0][2] == PESELS[0]
    rules = state["rules"]
    assert {r["column"] for r in rules} == {1, 2, 3}

    prev = ready_client.post(f"/api/tables/{item['id']}/preview", json={"rules": rules}).json()
    assert prev["tables"][0]["rows"][0][2] == "<PL_PESEL>"

    rules = [r for r in rules if r["column"] != 3]  # użytkownik zostawia e-mail
    saved = ready_client.put(f"/api/tables/{item['id']}/rules", json={"rules": rules})
    assert saved.status_code == 200
    assert len(ready_client.get(f"/api/tables/{item['id']}").json()["state"]["rules"]) == 2

    resp = ready_client.post(
        f"/api/tables/{item['id']}/export",
        json={"rules": rules, "note": {"udip": True, "person": "Anna Urzędnik"}},
    )
    assert resp.status_code == 200, resp.text
    info = resp.json()["export"]
    assert info["filename"] == "lista_zanonimizowany.xlsx"
    assert info["original_unchanged"] is True and info["leaked_values"] == 0
    assert info["note_added"] is True

    data = ready_client.get(resp.json()["download_url"]).content
    wb = openpyxl.load_workbook(io.BytesIO(data))
    values = [str(c.value) for row in wb["Lista"].iter_rows() for c in row]
    assert not any(p in v for p in PESELS for v in values)
    assert "osoba1@example.com" in values
    assert "Wyłączenie jawności" in wb.sheetnames


def test_tables_reject_other_formats(ready_client: TestClient, tmp_path: Path) -> None:
    src = tmp_path / "a.txt"
    src.write_text("PESEL 44051401359", encoding="utf-8")
    item = ready_client.post(
        "/api/documents/upload", files={"files": (src.name, src.read_bytes())}
    ).json()[0]
    assert ready_client.get(f"/api/tables/{item['id']}").status_code == 415


def _encrypted(text: str, start: int, end: int) -> str:
    return anonymize_text(
        _engine(),
        text,
        [Detection(entity_type="PERSON", start=start, end=end)],
        ProfileData(name="t", default_operator=OperatorConfig(type="encrypt")),
        KEY,
    ).text


def _engine():  # type: ignore[no-untyped-def]
    from presidio_anonymizer import AnonymizerEngine

    return AnonymizerEngine()


def test_deanonymize_round_trip() -> None:
    text = "Wniosek złożył Jan Kowalski, tel. 600 100 200."
    enc = _encrypted(text, 15, 27)
    assert "Jan Kowalski" not in enc
    result = deanonymize(enc, KEY)
    assert result.text == text
    assert len(result.items) == 1 and result.items[0].text == "Jan Kowalski"
    assert text[result.items[0].start : result.items[0].end] == "Jan Kowalski"


def test_deanonymize_wrong_key_and_invalid_key() -> None:
    enc = _encrypted("Jan Kowalski", 0, 12)
    result = deanonymize(enc, "A" * 16)
    assert result.text == enc and result.items == [] and result.failed == 1
    with pytest.raises(DeanonymizeError):
        deanonymize(enc, "krótki")


def test_deanonymize_api(ready_client: TestClient) -> None:
    enc = _encrypted("Jan Kowalski", 0, 12)
    assert "deanonymize" in ready_client.get("/api/permissions").json()["permissions"]
    resp = ready_client.post("/api/deanonymize", json={"text": f"[{enc}]", "key": KEY})
    assert resp.status_code == 200 and resp.json()["text"] == "[Jan Kowalski]"
    bad = ready_client.post("/api/deanonymize", json={"text": enc, "key": "abc"})
    assert bad.status_code == 422


def test_deanonymize_forbidden_in_server_mode(ready_client: TestClient) -> None:
    from app.core.config import Mode

    ready_client.app.state.settings.mode = Mode.SERVER  # type: ignore[attr-defined]
    resp = ready_client.post("/api/deanonymize", json={"text": "x", "key": KEY})
    assert resp.status_code == 403

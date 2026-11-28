import io
import time
import zipfile
from datetime import timedelta
from pathlib import Path

import docx
from fastapi.testclient import TestClient
from tests_helpers import make_contract

PESEL = "44051401359"


def _wait_job(client: TestClient, job: dict) -> dict:  # type: ignore[type-arg]
    for _ in range(500):
        job = client.get(f"/api/jobs/{job['id']}").json()
        if job["status"] in ("done", "error"):
            return job
        time.sleep(0.01)
    raise AssertionError("zadanie nie skończyło się")


def _profile_id(client: TestClient) -> int:
    return client.get("/api/profiles").json()[0]["id"]


def _upload(client: TestClient, path: Path) -> dict:  # type: ignore[type-arg]
    resp = client.post("/api/documents/upload", files={"files": (path.name, path.read_bytes())})
    assert resp.status_code == 201, resp.text
    return resp.json()[0]


def test_full_flow_upload_analyze_review_export(ready_client: TestClient, tmp_path: Path) -> None:
    src = make_contract(tmp_path / "umowa.docx")
    item = _upload(ready_client, src)
    assert item["status"] == "new"

    job = ready_client.post(
        f"/api/documents/{item['id']}/analyze", json={"profile_id": _profile_id(ready_client)}
    ).json()
    assert _wait_job(ready_client, job)["status"] == "done"

    full = ready_client.get(f"/api/documents/{item['id']}").json()
    assert full["status"] == "review"
    seg = next(s for s in full["segments"] if PESEL in s["text"])
    assert any(d["entity_type"] == "PL_PESEL" for d in seg["detections"])

    # Ręczna poprawka: dodaj wykrycie „Klient” jako osobę
    start = seg["text"].index("Klient")
    manual = seg["detections"] + [
        {"entity_type": "PERSON", "start": start, "end": start + 6, "manual": True}
    ]
    resp = ready_client.put(
        f"/api/documents/{item['id']}/detections",
        json={"segment_id": seg["id"], "detections": manual},
    )
    assert resp.status_code == 200

    resp = ready_client.post(f"/api/documents/{item['id']}/export", json={})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["export"]["filename"] == "umowa_zanonimizowany.docx"
    assert body["export"]["original_unchanged"] is True
    assert body["export"]["leaked_values"] == 0

    exported = ready_client.get(body["download_url"])
    text = "\n".join(p.text for p in docx.Document(io.BytesIO(exported.content)).paragraphs)
    assert PESEL not in text and "<PL_PESEL>" in text and "Klient" not in text

    # Drugi eksport nie nadpisuje pierwszego
    second = ready_client.post(f"/api/documents/{item['id']}/export", json={}).json()
    assert second["export"]["filename"] == "umowa_zanonimizowany (2).docx"


def test_open_path_keeps_original_and_exports_to_folder(
    ready_client: TestClient, tmp_path: Path
) -> None:
    source_dir = tmp_path / "moje"
    source_dir.mkdir()
    src = make_contract(source_dir / "umowa.docx")
    original = src.read_bytes()
    out_dir = tmp_path / "wyniki"
    out_dir.mkdir()
    (out_dir / "umowa_zanonimizowany.docx").write_bytes(b"istniejacy")

    item = ready_client.post("/api/documents/open-path", json={"path": str(src)}).json()
    job = ready_client.post(
        f"/api/documents/{item['id']}/analyze", json={"profile_id": _profile_id(ready_client)}
    ).json()
    _wait_job(ready_client, job)
    resp = ready_client.post(
        f"/api/documents/{item['id']}/export", json={"target_dir": str(out_dir)}
    )
    assert resp.status_code == 200, resp.text
    saved = Path(resp.json()["export"]["saved_to"])
    assert saved.name == "umowa_zanonimizowany (2).docx"
    assert (out_dir / "umowa_zanonimizowany.docx").read_bytes() == b"istniejacy"  # nie nadpisano
    assert src.read_bytes() == original  # oryginał bez zmian


def test_export_refuses_workspace_folder(ready_client: TestClient, tmp_path: Path) -> None:
    item = _upload(ready_client, make_contract(tmp_path / "u.docx"))
    job = ready_client.post(
        f"/api/documents/{item['id']}/analyze", json={"profile_id": _profile_id(ready_client)}
    ).json()
    _wait_job(ready_client, job)
    resp = ready_client.post(
        f"/api/documents/{item['id']}/export", json={"target_dir": str(tmp_path / "robocze")}
    )
    assert resp.status_code == 422


def test_unsupported_upload(ready_client: TestClient) -> None:
    resp = ready_client.post("/api/documents/upload", files={"files": ("skan.pdf", b"%PDF")})
    assert resp.status_code == 415


def test_export_requires_analysis(ready_client: TestClient, tmp_path: Path) -> None:
    item = _upload(ready_client, make_contract(tmp_path / "u.docx"))
    assert ready_client.post(f"/api/documents/{item['id']}/export", json={}).status_code == 409


def test_batch_folder_writes_exports_and_report(ready_client: TestClient, tmp_path: Path) -> None:
    source_dir = tmp_path / "zrodlo"
    source_dir.mkdir()
    make_contract(source_dir / "a.docx")
    (source_dir / "b.txt").write_text(f"PESEL {PESEL}", encoding="utf-8")
    (source_dir / "pomin.pdf").write_bytes(b"%PDF")
    out_dir = tmp_path / "wyniki"
    out_dir.mkdir()

    bad = ready_client.post(
        "/api/batch",
        json={
            "profile_id": _profile_id(ready_client),
            "source_dir": str(source_dir),
            "target_dir": str(source_dir),
        },
    )
    assert bad.status_code == 422

    job = ready_client.post(
        "/api/batch",
        json={
            "profile_id": _profile_id(ready_client),
            "source_dir": str(source_dir),
            "target_dir": str(out_dir),
        },
    ).json()
    job = _wait_job(ready_client, job)
    assert job["status"] == "done", job
    assert job["result"]["files"] == 2 and job["result"]["ok"] == 2
    assert {r["kod"] for r in job["result"]["rows"]} == {"ok"}
    assert (out_dir / "b_zanonimizowany.txt").read_text(encoding="utf-8") == "PESEL <PL_PESEL>"
    assert (out_dir / "raport_anonimizacji.csv").exists()
    assert PESEL not in (out_dir / "raport_anonimizacji.csv").read_text(encoding="utf-8-sig")


def test_batch_uploads_zip(ready_client: TestClient, tmp_path: Path) -> None:
    a = _upload(ready_client, make_contract(tmp_path / "a.docx"))
    txt = tmp_path / "a.txt"
    txt.write_text(f"PESEL {PESEL}", encoding="utf-8")
    b = _upload(ready_client, txt)
    job = ready_client.post(
        "/api/batch", json={"profile_id": _profile_id(ready_client), "item_ids": [a["id"], b["id"]]}
    ).json()
    job = _wait_job(ready_client, job)
    zip_resp = ready_client.get(f"/api/batch/{job['result']['batch']}/download")
    names = zipfile.ZipFile(io.BytesIO(zip_resp.content)).namelist()
    assert set(names) == {
        "a_zanonimizowany.docx",
        "a_zanonimizowany.txt",
        "raport_anonimizacji.csv",
    }


def test_retention_cleanup(ready_client: TestClient, tmp_path: Path) -> None:
    item = _upload(ready_client, make_contract(tmp_path / "u.docx"))
    ws = ready_client.app.state.workspace  # type: ignore[attr-defined]
    stored = ws.get(item["id"], "local")
    ws.save(stored)
    ws.retention = timedelta(seconds=-1)
    assert ws.cleanup_expired() >= 1
    assert ready_client.get(f"/api/documents/{item['id']}").status_code == 404

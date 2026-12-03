"""Obrazy z operatorem „Szyfrowanie (odwracalne)”: eksport zamalowany, plik szyfrogramu
obok, przywrócenie kluczem na ekranie Deanonimizacja; inne operatory nieodwracalne."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from test_images_screen import _analyze, _ocr_text, _wait
from test_images_screen import analyzer as analyzer  # noqa: F401 – silnik z rozpoznawaczem osoby
from test_pdf_images import PESEL, make_scan_image, needs_ocr

from app.documents import ocr

KEY = "WmZq4t7w!z%C&F)J"


def _profile(client: TestClient, operators: dict[str, str], default: str = "replace") -> int:
    body = {
        "name": f"Obrazy {default} {sorted(operators.items())}",
        "default_operator": {"type": default},
        "operators": {e: {"type": t} for e, t in operators.items()},
    }
    resp = client.post("/api/profiles", json=body)
    assert resp.status_code == 201, resp.text
    return int(resp.json()["id"])


def _analyze_with(client: TestClient, item_id: str, profile_id: int) -> None:
    job = client.post(f"/api/documents/{item_id}/analyze", json={"profile_id": profile_id})
    _wait(client, job.json()["id"])


def _upload(client: TestClient, path: Path) -> str:
    resp = client.post("/api/documents/upload", files={"files": (path.name, path.read_bytes())})
    assert resp.status_code == 201, resp.text
    return str(resp.json()[0]["id"])


def _restore(
    client: TestClient,
    name: str,
    image: bytes,
    sidecar: bytes,
    key: str,
    target_dir: Path | None = None,
):  # type: ignore[no-untyped-def]
    data = {"key": key}
    if target_dir is not None:
        data["target_dir"] = str(target_dir)
    return client.post(
        "/api/deanonymize/image",
        files={
            "image": (name, image, "image/png"),
            "data": ("szyfrogram.json", sidecar, "application/json"),
        },
        data=data,
    )


def _stripes(path: Path) -> Path:
    """Obraz w kolorowe paski, żeby przywrócenie dało się sprawdzić co do piksela."""
    img = Image.new("RGB", (200, 100))
    img.putdata([((x * 7) % 256, (y * 5) % 256, 120) for y in range(100) for x in range(200)])
    img.save(path)
    return path


def test_encrypted_area_is_restored_with_key(
    ready_client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Prostokąt z operatorem „encrypt” wraca po podaniu klucza; prostokąt z innym
    operatorem zostaje czarny także po przywróceniu."""
    monkeypatch.setattr(ocr, "ocr_words", lambda image: [])
    src = _stripes(tmp_path / "zdjecie.png")
    with Image.open(src) as img:
        original = img.convert("RGB")
    item_id = _upload(ready_client, src)
    pid = _profile(ready_client, {"OTHER": "redact"}, default="encrypt")
    _analyze_with(ready_client, item_id, pid)
    regions = [
        {"page": 0, "x0": 0.1, "y0": 0.1, "x1": 0.4, "y1": 0.5},  # MANUAL_AREA → encrypt
        {"page": 0, "x0": 0.6, "y0": 0.5, "x1": 0.9, "y1": 0.9, "entity_type": "OTHER"},
    ]
    r = ready_client.put(
        f"/api/documents/{item_id}/review", json={"action": "add_area", "regions": regions}
    )
    assert r.status_code == 200, r.text

    out_dir = tmp_path / "eksport"
    out_dir.mkdir()
    resp = ready_client.post(
        f"/api/documents/{item_id}/export",
        json={"encryption_key": KEY, "target_dir": str(out_dir)},
    )
    assert resp.status_code == 200, resp.text
    info = resp.json()["export"]
    assert info["key_file"] == "zdjecie_zanonimizowany_szyfrogram.json"
    assert info["original_unchanged"] is True
    exported = out_dir / "zdjecie_zanonimizowany.png"
    sidecar = out_dir / "zdjecie_zanonimizowany_szyfrogram.json"
    assert sorted(p.name for p in out_dir.iterdir()) == [exported.name, sidecar.name]
    with Image.open(exported) as img:
        rgb = img.convert("RGB")
        assert rgb.getpixel((50, 30)) == (0, 0, 0)
        assert rgb.getpixel((150, 70)) == (0, 0, 0)
    assert b"iVBORw0KGgo" not in sidecar.read_bytes()  # brak jawnych fragmentów PNG

    image, data = exported.read_bytes(), sidecar.read_bytes()
    bad = _restore(ready_client, exported.name, image, data, "x" * 16)
    assert bad.status_code == 422 and "klucz" in bad.json()["detail"].lower()
    other = _restore(ready_client, exported.name, src.read_bytes(), data, KEY)
    assert other.status_code == 422 and "nie pasuje" in other.json()["detail"]
    short = _restore(ready_client, exported.name, image, data, "krotki")
    assert short.status_code == 422

    ok = _restore(ready_client, exported.name, image, data, KEY)
    assert ok.status_code == 200, ok.text
    assert ok.headers["x-restored-areas"] == "1"
    assert 'filename="zdjecie_odszyfrowany.png"' in ok.headers["content-disposition"]
    with Image.open(io.BytesIO(ok.content)) as img:
        rgb = img.convert("RGB")
        for xy in ((50, 30), (21, 11), (79, 49)):
            assert rgb.getpixel(xy) == original.getpixel(xy)  # przywrócone
        assert rgb.getpixel((150, 70)) == (0, 0, 0)  # zakryte nieodwracalnie
        assert rgb.getpixel((190, 5)) == original.getpixel((190, 5))

    # zapis w folderze (tryb stanowiskowy), bez nadpisywania
    restored_dir = tmp_path / "odszyfrowane"
    restored_dir.mkdir()
    for expected in ("zdjecie_odszyfrowany.png", "zdjecie_odszyfrowany (2).png"):
        saved = _restore(ready_client, exported.name, image, data, KEY, restored_dir)
        assert saved.status_code == 200, saved.text
        assert saved.json()["filename"] == expected and saved.json()["restored"] == 1

    entries = ready_client.get("/api/audit").json()["entries"]
    restores = [e for e in entries if e["operation"] == "deanonymize_image"]
    assert restores and any(e["counts"] == {"ENCRYPTED_AREA": 1} for e in restores)


def test_without_encrypt_operator_no_key_file(
    ready_client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ocr, "ocr_words", lambda image: [])
    item_id = _upload(ready_client, _stripes(tmp_path / "foto.png"))
    _analyze(ready_client, item_id)
    region = {"page": 0, "x0": 0.1, "y0": 0.1, "x1": 0.4, "y1": 0.5}
    ready_client.put(
        f"/api/documents/{item_id}/review", json={"action": "add_area", "regions": [region]}
    )
    resp = ready_client.post(f"/api/documents/{item_id}/export", json={"encryption_key": KEY})
    assert resp.json()["export"]["key_file"] is None


def test_restore_rejects_non_image_and_bad_sidecar(ready_client: TestClient) -> None:
    assert _restore(ready_client, "umowa.docx", b"x", b"{}", KEY).status_code == 415
    png = io.BytesIO()
    Image.new("RGB", (10, 10)).save(png, format="PNG")
    resp = _restore(ready_client, "a.png", png.getvalue(), b"{}", KEY)
    assert resp.status_code == 422 and "nie jest plik szyfrogramu" in resp.json()["detail"]


@needs_ocr
def test_encrypted_pesel_restored_name_stays_covered(
    ready_client: TestClient, tmp_path: Path
) -> None:
    """PESEL szyfrowany (odwracalny), osoba zastąpiona (nieodwracalna)."""
    item_id = _upload(ready_client, make_scan_image(tmp_path / "wniosek.png"))
    pid = _profile(ready_client, {"PL_PESEL": "encrypt", "PERSON": "replace"})
    _analyze_with(ready_client, item_id, pid)
    body = ready_client.post(
        f"/api/documents/{item_id}/export", json={"encryption_key": KEY}
    ).json()
    exported = ready_client.get(body["download_url"]).content
    assert PESEL not in _ocr_text(exported)
    sidecar = ready_client.get(
        f"/api/documents/{item_id}/exports/{body['export']['key_file']}"
    ).content
    ok = _restore(ready_client, "wniosek_zanonimizowany.png", exported, sidecar, KEY)
    assert ok.status_code == 200, ok.text
    text = _ocr_text(ok.content)
    assert PESEL in text.replace(" ", "")
    assert "Kowalski" not in text

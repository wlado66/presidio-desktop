"""Bezpieczeństwo wczytywania plików: bomby ZIP (ZIP, ZIPX, DOCX, XLSX, pakiet DOCX w paczce
Legislatora) oraz XXE i „billion laughs” w XML (DOCX, XLSX, XML)."""

import io
import time
import zipfile
from pathlib import Path
from types import SimpleNamespace

import docx
import openpyxl
import pytest
from fastapi.testclient import TestClient
from tests_helpers import make_contract

from app.documents import archive_limits, zip_files
from app.documents.archive_limits import ArchiveLimits
from app.documents.base import UnsupportedFormatError
from app.documents.docx_files import _XmlPart
from app.documents.registry import handler_for

PESEL = "44051401359"
BOMB_SIZE = 20 * 1024 * 1024  # 20 MB zer → ok. 20 KB po kompresji (stopień ~1000)
SECRET = "TAJNE-XXE-7f3a"


def _with_member(src: Path, dst: Path, name: str, data: bytes) -> Path:
    """Kopia pakietu z dodatkowym plikiem (kompresja Deflate)."""
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            zout.writestr(info, zin.read(info))
        zout.writestr(name, data)
    return dst


def _patched(src: Path, dst: Path, member: str, change) -> Path:  # type: ignore[no-untyped-def]
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            data = zin.read(info)
            if info.filename == member:
                data = change(data.decode("utf-8")).encode("utf-8")
            zout.writestr(info, data)
    return dst


def _xlsx(path: Path, text: str = "Jan Kowalski") -> Path:
    wb = openpyxl.Workbook()
    wb.active["A1"] = text
    wb.save(path)
    return path


def _forbid(monkeypatch: pytest.MonkeyPatch, target: object, name: str) -> None:
    """Biblioteka nie może nawet zacząć rozpakowywać spreparowanego pliku."""

    def fail(*_a: object, **_k: object) -> None:
        raise AssertionError(f"{name} wywołane dla bomby ZIP")

    monkeypatch.setattr(target, name, fail)


# --- bomby ZIP ----------------------------------------------------------------------


def test_docx_zip_bomb_rejected_before_parsing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bomb = _with_member(
        make_contract(tmp_path / "c.docx"), tmp_path / "bomba.docx", "word/media/x.bin",
        bytes(BOMB_SIZE),
    )  # fmt: skip
    _forbid(monkeypatch, docx, "Document")
    handler = handler_for(bomb)
    for call in (handler.extract, handler.all_text):
        with pytest.raises(UnsupportedFormatError, match="bomba ZIP"):
            call(bomb)


def test_xlsx_zip_bomb_rejected_before_parsing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bomb = _with_member(
        _xlsx(tmp_path / "a.xlsx"), tmp_path / "bomba.xlsx", "xl/x.bin", bytes(BOMB_SIZE)
    )
    _forbid(monkeypatch, openpyxl, "load_workbook")
    with pytest.raises(UnsupportedFormatError, match="bomba ZIP"):
        handler_for(bomb).extract(bomb)


def test_office_total_size_and_member_limits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    src = make_contract(tmp_path / "c.docx")
    monkeypatch.setattr(
        archive_limits, "OFFICE_LIMITS", ArchiveLimits(10_000, 1024, 200, 10 * 1024 * 1024)
    )
    with pytest.raises(UnsupportedFormatError, match="po rozpakowaniu przekracza"):
        handler_for(src).extract(src)
    monkeypatch.setattr(
        archive_limits, "OFFICE_LIMITS", ArchiveLimits(3, 10**9, 200, 10 * 1024 * 1024)
    )
    with pytest.raises(UnsupportedFormatError, match="ponad 3 plików"):
        handler_for(src).extract(src)


def test_zip_archive_bomb_and_limits(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bomb = tmp_path / "bomba.zip"
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("notatka.txt", bytes(BOMB_SIZE))
    with pytest.raises(UnsupportedFormatError, match="bomba ZIP"):
        handler_for(bomb).extract(bomb)

    many = tmp_path / "duzo.zip"
    with zipfile.ZipFile(many, "w") as zf:
        for i in range(6):
            zf.writestr(f"p{i}.txt", "x")
    monkeypatch.setattr(zip_files, "ZIP_LIMITS", ArchiveLimits(5, 10**9, 200, 10 * 1024 * 1024))
    with pytest.raises(UnsupportedFormatError, match="ponad 5 plików"):
        handler_for(many).extract(many)
    monkeypatch.setattr(zip_files, "ZIP_LIMITS", ArchiveLimits(100, 3, 200, 10 * 1024 * 1024))
    with pytest.raises(UnsupportedFormatError, match="po rozpakowaniu przekracza"):
        handler_for(many).extract(many)


def test_legislator_package_with_docx_bomb_inside(tmp_path: Path) -> None:
    """Content/LegalAct.dat to pakiet DOCX w paczce: zapisany bez kompresji (Stored), więc
    zewnętrzne archiwum wygląda niewinnie, a bomba jest dopiero w środku."""
    inner = _with_member(
        make_contract(tmp_path / "c.docx"), tmp_path / "b.docx", "word/media/x.bin",
        bytes(BOMB_SIZE),
    )  # fmt: skip
    package = tmp_path / "legislator.zipx"
    with zipfile.ZipFile(package, "w", zipfile.ZIP_STORED) as zf:
        zf.writestr("akt.xml", "<akt/>")
        zf.write(inner, "Content/LegalAct.dat")
    with pytest.raises(UnsupportedFormatError, match="bomba ZIP"):
        handler_for(package).extract(package)


def test_bomb_upload_is_refused_and_leaves_nothing(
    ready_client: TestClient, tmp_path: Path
) -> None:
    bomb = _with_member(
        _xlsx(tmp_path / "a.xlsx"), tmp_path / "bomba.xlsx", "xl/x.bin", bytes(BOMB_SIZE)
    )
    started = time.monotonic()
    resp = ready_client.post(
        "/api/documents/upload", files={"files": (bomb.name, bomb.read_bytes())}
    )
    assert resp.status_code == 400
    assert "bomba ZIP" in resp.json()["detail"]
    assert time.monotonic() - started < 10
    assert ready_client.get("/api/documents").json() == []
    workspace = tmp_path / "robocze"
    assert not [p for p in workspace.iterdir() if p.is_dir()]


def test_normal_office_files_pass_limits(tmp_path: Path) -> None:
    doc = make_contract(tmp_path / "c.docx")
    assert any(PESEL in s.text for s in handler_for(doc).extract(doc))
    xlsx = _xlsx(tmp_path / "a.xlsx", "Jan Kowalski")
    assert any("Kowalski" in s.text for s in handler_for(xlsx).extract(xlsx))


# --- XXE i „billion laughs” ----------------------------------------------------------


@pytest.fixture
def secret_uri(tmp_path: Path) -> str:
    secret = tmp_path / "sekret.txt"
    secret.write_text(SECRET, encoding="utf-8")
    return secret.as_uri()


def _xxe(uri: str) -> str:
    return f'<!DOCTYPE r [<!ENTITY x SYSTEM "{uri}">]>'


LOL = (
    '<!DOCTYPE r [<!ENTITY a "aaaaaaaaaa">'
    + "".join(f'<!ENTITY {chr(98 + i)} "{("&" + chr(97 + i) + ";") * 10}">' for i in range(9))
    + "]>"
)  # &j; = 10^10 znaków


def _inject(decl: str, ref: str):  # type: ignore[no-untyped-def]
    def change(xml: str) -> str:
        head, rest = xml.split("?>", 1) if xml.startswith("<?xml") else ("", xml)
        head = head + "?>" if head else ""
        return head + decl + rest.replace("Jan Kowalski", f"Jan {ref}")

    return change


def _docx(tmp_path: Path, decl: str, ref: str) -> Path:
    base = tmp_path / "baza.docx"
    d = docx.Document()
    d.add_paragraph("Jan Kowalski")
    d.save(str(base))
    return _patched(base, tmp_path / "zly.docx", "word/document.xml", _inject(decl, ref))


def _xlsx_evil(tmp_path: Path, decl: str, ref: str) -> Path:
    base = _xlsx(tmp_path / "baza.xlsx")
    return _patched(base, tmp_path / "zly.xlsx", "xl/worksheets/sheet1.xml", _inject(decl, ref))


def _xml(tmp_path: Path, decl: str, ref: str) -> Path:
    path = tmp_path / "zly.xml"
    path.write_text(f'<?xml version="1.0"?>{decl}<akt>Jan {ref}</akt>', encoding="utf-8")
    return path


def _read(path: Path) -> str:
    """Tekst widziany przez aplikację; odrzucenie pliku też jest bezpiecznym wynikiem."""
    handler = handler_for(path)
    try:
        return " ".join(s.text for s in handler.extract(path)) + handler.all_text(path)
    except Exception as exc:  # noqa: BLE001
        return f"odrzucony: {exc}"


@pytest.mark.parametrize("make", [_docx, _xlsx_evil, _xml])
def test_external_entity_is_not_resolved(tmp_path: Path, secret_uri: str, make) -> None:  # type: ignore[no-untyped-def]
    assert SECRET not in _read(make(tmp_path, _xxe(secret_uri), "&x;"))


@pytest.mark.parametrize("make", [_docx, _xlsx_evil, _xml])
def test_entity_expansion_bomb_fails_fast(tmp_path: Path, make) -> None:  # type: ignore[no-untyped-def]
    path = make(tmp_path, LOL, "&j;")
    started = time.monotonic()
    text = _read(path)
    assert time.monotonic() - started < 5
    assert "a" * 1000 not in text


def test_docx_blob_part_parsed_without_entities(secret_uri: str) -> None:
    """Części DOCX, których python-docx nie parsuje (np. przypisy), czytamy własnym parserem."""
    blob = f'<?xml version="1.0"?>{_xxe(secret_uri)}<w:footnotes xmlns:w="urn:w">&x;</w:footnotes>'
    part = SimpleNamespace(partname="/word/footnotes.xml", blob=blob.encode())
    root = _XmlPart(part).root
    assert SECRET not in "".join(root.itertext())


@pytest.mark.parametrize("make", [_docx, _xlsx_evil])
@pytest.mark.parametrize("kind", ["xxe", "lol"])
def test_bad_xml_upload_gives_readable_error_and_no_leftovers(
    ready_client: TestClient, tmp_path: Path, secret_uri: str, make, kind: str
) -> None:  # type: ignore[no-untyped-def]
    """Po błędzie parsowania kopia robocza jest usuwana (openpyxl zostawiał plik otwarty,
    więc na Windows kopia z danymi zostawała na dysku, a API zwracało błąd 500)."""
    decl, ref = (_xxe(secret_uri), "&x;") if kind == "xxe" else (LOL, "&j;")
    path = make(tmp_path, decl, ref)
    resp = ready_client.post(
        "/api/documents/upload", files={"files": (path.name, path.read_bytes())}
    )
    if resp.status_code == 201:  # python-docx pomija nierozwiązaną encję zewnętrzną
        assert kind == "xxe" and make is _docx
        assert SECRET not in str(ready_client.get(f"/api/documents/{resp.json()[0]['id']}").json())
        return
    assert resp.status_code == 400, resp.text
    assert "niepoprawny XML" in resp.json()["detail"]
    assert SECRET not in resp.text
    workspace = tmp_path / "robocze"
    assert not [p for p in workspace.iterdir() if p.is_dir()]


def test_zip_bomb_constants_are_sane() -> None:
    assert archive_limits.ZIP_LIMITS.max_total == 1024 * 1024 * 1024
    assert archive_limits.OFFICE_LIMITS.max_total <= archive_limits.ZIP_LIMITS.max_total
    # Bomba z testów naprawdę przekracza próg stopnia kompresji.
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("x", bytes(BOMB_SIZE))
    with zipfile.ZipFile(buf) as zf:
        info = zf.infolist()[0]
    assert info.file_size > archive_limits.OFFICE_LIMITS.max_ratio * info.compress_size

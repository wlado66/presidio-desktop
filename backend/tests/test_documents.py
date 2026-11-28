import csv
from pathlib import Path

import docx
import openpyxl
import pytest
from docx.shared import Pt
from openpyxl.comments import Comment

from app.documents.base import UnsupportedFormatError
from app.documents.registry import handler_for

SECRET = "Jan Kowalski"


def _replace_all(segments, old: str = SECRET, new: str = "<PERSON>") -> dict[str, str]:  # type: ignore[no-untyped-def]
    return {s.id: s.text.replace(old, new) for s in segments if old in s.text}


def make_docx(path: Path) -> Path:
    d = docx.Document()
    p = d.add_paragraph("Umowę zawarł ")
    bold = p.add_run("Jan")
    bold.bold = True
    p.add_run(" Kowalski").italic = True
    p.add_run(", zwany dalej Klientem.")
    table = d.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Imię i nazwisko"
    table.cell(0, 1).text = SECRET
    d.sections[0].header.paragraphs[0].text = f"Akta: {SECRET}"
    d.sections[0].footer.paragraphs[0].text = f"Przygotował: {SECRET}"
    d.add_comment(
        d.paragraphs[0].runs[0], text=f"Sprawdzić dane {SECRET}", author=SECRET, initials="JK"
    )
    d.core_properties.author = SECRET
    d.core_properties.title = f"Umowa {SECRET}"
    d.paragraphs[0].runs[0].font.size = Pt(14)
    d.save(str(path))
    return path


def test_docx_extract_covers_all_parts(tmp_path: Path) -> None:
    src = make_docx(tmp_path / "umowa.docx")
    segments = handler_for(src).extract(src)
    locations = {s.location.split(",")[0] for s in segments if SECRET in s.text}
    assert {"Treść", "Nagłówek", "Stopka", "Komentarz"} <= locations
    body = next(s for s in segments if s.text.startswith("Umowę"))
    assert body.text == "Umowę zawarł Jan Kowalski, zwany dalej Klientem."


def test_docx_write_keeps_formatting_and_removes_secret(tmp_path: Path) -> None:
    src = make_docx(tmp_path / "umowa.docx")
    before = src.read_bytes()
    handler = handler_for(src)
    out = tmp_path / "wynik.docx"
    handler.write(src, out, _replace_all(handler.extract(src)))

    assert src.read_bytes() == before  # oryginał bez zmian
    assert SECRET not in handler.all_text(out)
    result = docx.Document(str(out))
    para = result.paragraphs[0]
    assert para.text == "Umowę zawarł <PERSON>, zwany dalej Klientem."
    assert para.runs[0].font.size == Pt(14)  # formatowanie niezmienionego fragmentu zostaje
    replaced = next(r for r in para.runs if r.text == "<PERSON>")
    assert replaced.bold  # zamiana trafia do pierwszego fragmentu z danymi
    assert result.core_properties.author == ""
    assert result.tables[0].cell(0, 1).text == "<PERSON>"


def test_docx_multiple_changes_in_one_paragraph_keep_middle_formatting(tmp_path: Path) -> None:
    d = docx.Document()
    p = d.add_paragraph("PESEL 44051401359 ")
    p.add_run("ważny").bold = True
    p.add_run(" tel. 600123456")
    src = tmp_path / "a.docx"
    d.save(str(src))
    handler = handler_for(src)
    seg = handler.extract(src)[0]
    new = seg.text.replace("44051401359", "<PL_PESEL>").replace("600123456", "<PHONE_NUMBER>")
    out = tmp_path / "b.docx"
    handler.write(src, out, {seg.id: new})
    runs = docx.Document(str(out)).paragraphs[0].runs
    assert "".join(r.text for r in runs) == new
    assert any(r.bold and r.text == "ważny" for r in runs)


def test_docx_tracked_deletion_is_removed(tmp_path: Path) -> None:
    src = make_docx(tmp_path / "u.docx")
    d = docx.Document(str(src))
    from docx.oxml import parse_xml
    from docx.oxml.ns import nsdecls

    deleted = parse_xml(
        f'<w:del {nsdecls("w")} w:id="9" w:author="{SECRET}"><w:r>'
        "<w:delText>Stary PESEL 44051401359</w:delText></w:r></w:del>"
    )
    d.paragraphs[0]._p.append(deleted)
    d.save(str(src))
    handler = handler_for(src)
    out = tmp_path / "o.docx"
    handler.write(src, out, _replace_all(handler.extract(src)))
    assert "44051401359" not in handler.all_text(out)
    import zipfile

    with zipfile.ZipFile(out) as z:
        raw = b"".join(z.read(n) for n in z.namelist())
    assert SECRET.encode() not in raw  # także w atrybutach (autor zmian i komentarzy)


def test_xlsx_roundtrip(tmp_path: Path) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = SECRET
    ws["A1"] = "Nazwisko"
    ws["B1"] = SECRET
    ws["B2"] = 44051401359  # PESEL zapisany jako liczba
    ws["B3"] = "=CONCAT(B1)"
    ws["B1"].comment = Comment(f"Dane od {SECRET}", SECRET)
    wb.properties.creator = SECRET
    src = tmp_path / "dane.xlsx"
    wb.save(src)

    handler = handler_for(src)
    segments = handler.extract(src)
    texts = {s.id: s.text for s in segments}
    assert texts["s0:B2"] == "44051401359"
    assert "s0:B3" not in texts  # formuła pomijana
    repl = _replace_all(segments)
    repl["s0:B2"] = "<PL_PESEL>"
    out = tmp_path / "wynik.xlsx"
    handler.write(src, out, repl)
    assert SECRET not in handler.all_text(out)
    res = openpyxl.load_workbook(out)
    assert res.worksheets[0].title == "<PERSON>"
    assert res.worksheets[0]["B2"].value == "<PL_PESEL>"
    assert res.worksheets[0]["B1"].comment.author == "Anonimizator"
    assert res.properties.creator in (None, "openpyxl")  # openpyxl wpisuje własną nazwę


def test_txt_preserves_separators_and_cp1250(tmp_path: Path) -> None:
    src = tmp_path / "notatka.txt"
    src.write_bytes(f"Zażółć gęślą jaźń\r\n\r\nKlient: {SECRET}\r\nkoniec".encode("cp1250"))
    handler = handler_for(src)
    segments = handler.extract(src)
    assert len(segments) == 2
    out = tmp_path / "wynik.txt"
    handler.write(src, out, _replace_all(segments))
    assert out.read_bytes() == "Zażółć gęślą jaźń\r\n\r\nKlient: <PERSON>\r\nkoniec".encode(
        "cp1250"
    )


def test_csv_semicolon(tmp_path: Path) -> None:
    src = tmp_path / "lista.csv"
    src.write_text(f"imie;pesel\n{SECRET};44051401359\n", encoding="utf-8")
    handler = handler_for(src)
    segments = handler.extract(src)
    assert any(s.location == "Wiersz 2, kolumna 1" for s in segments)
    out = tmp_path / "wynik.csv"
    handler.write(src, out, _replace_all(segments))
    rows = list(csv.reader(out.open(encoding="utf-8"), delimiter=";"))
    assert rows[1] == ["<PERSON>", "44051401359"]


def test_unsupported_format() -> None:
    with pytest.raises(UnsupportedFormatError):
        handler_for("plik.odt")


def test_propagate_detections_marks_other_occurrences() -> None:
    from app.text.service import Detection
    from app.workspace.models import SegmentState
    from app.workspace.service import propagate_detections

    segs = [
        SegmentState(
            id="a",
            location="1",
            text="Wniosek Ewa Malinska.",
            detections=[Detection(entity_type="PERSON", start=8, end=20, score=0.85)],
        ),
        SegmentState(
            id="b",
            location="2",
            text="EWA MALINSKA\nKIEROWNIK\nEWA MALINSKA",
            detections=[Detection(entity_type="PERSON", start=0, end=12, score=0.85)],
        ),
        SegmentState(id="c", location="3", text="Ewa Malinskaya to inna osoba.", detections=[]),
        SegmentState(
            id="d",
            location="4",
            text="MIASTA TESTOWO. Testowo Testowo Testowo TESTOWO TESTOWO TESTOWO TESTOWO",
            detections=[Detection(entity_type="PERSON", start=7, end=14, score=0.85)],
        ),
    ]
    assert propagate_detections(segs) == 1  # TESTOWO: wykryte w 1 z 5 wystąpień – pomijamy
    d = segs[1].detections[1]
    assert segs[1].text[d.start : d.end] == "EWA MALINSKA" and d.entity_type == "PERSON"
    assert d.explanation is not None and d.explanation.recognizer == "Powtórzenie w pliku"
    assert segs[2].detections == []  # tylko całe słowa

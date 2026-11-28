from pathlib import Path

import docx


def make_contract(path: Path) -> Path:
    d = docx.Document()
    d.add_paragraph("Umowa zlecenia")
    p = d.add_paragraph("Klient: PESEL ")
    p.add_run("44051401359").bold = True
    p.add_run(", e-mail jan.kowalski@example.com.")
    d.sections[0].footer.paragraphs[0].text = "NIP 123-456-32-18"
    d.save(str(path))
    return path

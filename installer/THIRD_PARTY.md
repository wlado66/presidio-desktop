# Składniki zewnętrzne i licencje

Anonimizator jest przeznaczony wyłącznie do użytku wewnętrznego urzędu (decyzja właściciela z 28.11.2026).
Paczka instalacyjna zawiera poniższe składniki. Pełne teksty licencji pakietów Pythona są w katalogach
`python\Lib\site-packages\<pakiet>-<wersja>.dist-info\` (pliki `LICENSE*`).

## Składniki o licencjach z obowiązkami (copyleft)

| Składnik | Licencja | Uwagi |
|---|---|---|
| PyMuPDF (`fitz`, MuPDF) | AGPL-3.0 | Redakcja PDF. Zaakceptowana przez właściciela: wyłącznie użytek wewnętrzny, bez udostępniania aplikacji osobom trzecim. Kod w jednym module `backend/app/documents/pdf_redact.py`, wymienialny. |
| spaCy `pl_core_news_lg` | GPL-3.0 | Polski model NLP (dane treningowe NKJP). Użytek wewnętrzny. |
| ldap3 | LGPL-3.0 | Logowanie przez Active Directory (biblioteka używana bez zmian). |

## Pozostałe główne składniki

| Składnik | Licencja |
|---|---|
| Python 3.12 (embeddable) | PSF License |
| Presidio (analyzer, anonymizer, structured) | MIT |
| spaCy, `en_core_web_lg` | MIT |
| FastAPI, Starlette, Pydantic, uvicorn | MIT / BSD-3-Clause |
| SQLAlchemy, Alembic | MIT |
| python-docx, openpyxl | MIT |
| pdfplumber, pdfminer.six | MIT |
| pytesseract | Apache-2.0 |
| Pillow | MIT-CMU (HPND) |
| pandas, NumPy | BSD-3-Clause |
| argon2-cffi | MIT |
| cryptography | Apache-2.0 / BSD-3-Clause |
| pywebview | BSD-3-Clause |
| Tesseract OCR 5 (kompilacja UB Mannheim) i dane `pol`, `eng` | Apache-2.0 |
| WinSW 2 | MIT |
| React, Fluent UI v9, i18next, react-i18next | MIT |

Instalator zbudowano programem Inno Setup (licencja Inno Setup, darmowa także do zastosowań komercyjnych).

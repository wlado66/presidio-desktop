# Składniki zewnętrzne i licencje

Anonimizator jest udostępniany na licencji **GNU Affero General Public License v3.0**
(plik [LICENSE](LICENSE)). Poniżej składniki, z których korzysta aplikacja i paczka instalacyjna.
Pełne teksty licencji pakietów Pythona są w katalogach `<pakiet>-<wersja>.dist-info`
(w instalacji: `python\Lib\site-packages\`), pakietów npm w `node_modules/<pakiet>/LICENSE`.

Lista wygenerowana z `uv export --no-dev --all-extras` i `npm ls --omit=dev` (29.11.2026),
licencje z metadanych zainstalowanych pakietów. Narzędzia deweloperskie (pytest, ruff, mypy,
eslint, vite, vitest, Playwright…) nie trafiają do instalatora i nie są wymienione.

## Składniki z licencjami copyleft

| Składnik | Licencja | Zgodność z AGPL-3.0 |
|---|---|---|
| PyMuPDF / MuPDF (`pymupdf`, `pymupdf4llm`, `pymupdf_layout`) | AGPL-3.0 (albo komercyjna Artifex) | ta sama licencja; kod w `backend/app/documents/pdf_redact.py` |
| spaCy `pl_core_news_lg` (model, dołączany przez instalator) | GPL-3.0 | zgodna (GPL-3.0 §13 / AGPL-3.0 §13) |
| ldap3 | LGPL-3.0 | zgodna (biblioteka używana bez zmian) |
| certifi | MPL-2.0 | zgodna (plik danych używany bez zmian) |
| tqdm | MPL-2.0 AND MIT | zgodna |

## Składniki spoza menedżerów pakietów (paczka instalacyjna)

| Składnik | Licencja |
|---|---|
| Python 3.12 (embeddable) | PSF-2.0 |
| Tesseract OCR 5 (kompilacja UB Mannheim) i dane `pol`, `eng` | Apache-2.0 |
| spaCy `en_core_web_lg` | MIT |
| spaCy `pl_core_news_lg` | GPL-3.0 |
| WinSW 2 | MIT |
| Inno Setup (tylko budowanie instalatora) | licencja Inno Setup |

## Pakiety Pythona (zależności produkcyjne)

| Pakiet | Wersja | Licencja |
|---|---|---|
| alembic | 1.20.1 | MIT |
| annotated-doc | 0.0.7 | MIT |
| annotated-types | 0.8.0 | MIT |
| anyio | 4.16.0 | MIT |
| argon2-cffi | 25.1.0 | MIT |
| argon2-cffi-bindings | 26.2.0 | MIT |
| blis | 1.3.4 | BSD-3-Clause |
| bottle | 0.13.4 | MIT |
| catalogue | 2.0.10 | MIT |
| certifi | 2026.11.20 | MPL-2.0 |
| cffi | 2.1.1 | MIT-0 |
| charset-normalizer | 3.5.3 | MIT |
| click | 8.5.1 | BSD-3-Clause |
| cloudpathlib | 0.26.0 | MIT |
| clr-loader | 0.3.1 | MIT |
| colorama | 0.4.6 | BSD-3-Clause |
| confection | 1.3.4 | MIT |
| cryptography | 50.0.2 | Apache-2.0 OR BSD-3-Clause |
| cymem | 2.0.16 | MIT |
| et_xmlfile | 2.0.0 | MIT |
| fastapi | 0.165.0 | MIT |
| filelock | 4.3.2 | MIT |
| flatbuffers | 25.12.19 | Apache-2.0 |
| h11 | 0.16.0 | MIT |
| httpcore | 1.0.9 | BSD-3-Clause |
| httptools | 0.9.0 | MIT |
| httpx | 0.29.0 | BSD-3-Clause |
| idna | 3.20 | BSD-3-Clause |
| Jinja2 | 3.1.6 | BSD-3-Clause |
| ldap3 | 2.9.1 | LGPL-3.0 |
| lxml | 6.2.0 | BSD-3-Clause |
| Mako | 1.4.3 | MIT |
| markdown-it-py | 4.3.0 | MIT |
| MarkupSafe | 3.0.4 | BSD-3-Clause |
| mdurl | 0.1.2 | MIT |
| murmurhash | 1.0.16 | MIT |
| networkx | 3.7 | BSD-3-Clause |
| numpy | 2.4.6 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| onnxruntime | 1.32.0 | MIT |
| openpyxl | 3.1.5 | MIT |
| opentelemetry-api | 1.45.2 | Apache-2.0 |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause |
| pandas | 3.1.1 | BSD-3-Clause |
| pdfminer.six | 20260107 | MIT |
| pdfplumber | 0.11.11 | MIT |
| phonenumbers | 9.0.44 | Apache-2.0 |
| pillow | 13.0.0 | MIT-CMU |
| preshed | 3.0.13 | MIT |
| presidio_analyzer | 2.2.366 | MIT |
| presidio_anonymizer | 2.2.366 | MIT |
| presidio_structured | 0.0.10 | MIT |
| protobuf | 7.36.2 | BSD-3-Clause |
| proxy-tools | 0.1.0 | MIT |
| psutil | 7.2.2 | BSD-3-Clause |
| pyasn1 | 0.6.5 | BSD-2-Clause |
| pycparser | 3.12 | BSD-3-Clause |
| pydantic | 2.14.4 | MIT |
| pydantic-settings | 2.16.3 | MIT |
| pydantic_core | 2.50.5 | MIT |
| Pygments | 2.21.0 | BSD-2-Clause |
| pymupdf | 2.2 | AGPL-3.0 (albo licencja komercyjna Artifex) |
| pymupdf4llm | 2.2 | AGPL-3.0 (albo licencja komercyjna Artifex; zależność PyMuPDF 2.x, nieużywana bezpośrednio) |
| pymupdf_layout | 2.2 | AGPL-3.0 (pusty pakiet zgodności PyMuPDF 2.x) |
| pypdfium2 | 5.15.2 | BSD-3-Clause / Apache-2.0 (+ licencje PDFium) |
| pytesseract | 0.3.13 | Apache-2.0 |
| python-dateutil | 4.0.0 | BSD-3-Clause |
| python-docx | 1.2.0 | MIT |
| python-dotenv | 1.2.4 | BSD-3-Clause |
| python-multipart | 0.0.34 | Apache-2.0 |
| pythonnet | 3.2.1 | MIT |
| pywebview | 6.2.1 | BSD-3-Clause |
| PyYAML | 6.0.4 | MIT |
| regex | 2026.11.25 | Apache-2.0 AND CNRI-Python |
| requests | 2.34.2 | Apache-2.0 |
| requests-file | 3.0.1 | Apache-2.0 |
| rich | 15.0.0 | MIT |
| setuptools | 84.2.1 | MIT |
| shellingham | 1.5.4 | ISC |
| smart_open | 10.0.1 | MIT |
| spacy | 3.8.18 | MIT |
| spacy-legacy | 3.0.12 | MIT |
| spacy-loggers | 1.0.5 | MIT |
| SQLAlchemy | 2.1.9 | MIT |
| srsly | 2.5.6 | MIT |
| starlette | 1.10.0 | BSD-3-Clause |
| tabulate | 0.10.0 | MIT |
| thinc | 8.3.14 | MIT |
| tldextract | 5.4.0 | BSD-3-Clause |
| tqdm | 4.70.1 | MPL-2.0 AND MIT |
| typer | 0.29.3 | MIT |
| typing-inspection | 0.4.5 | MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |
| tzdata | 2026.6 | Apache-2.0 |
| urllib3 | 2.8.0 | MIT |
| uvicorn | 0.54.0 | BSD-3-Clause |
| wasabi | 1.1.3 | MIT |
| watchfiles | 1.3.0 | MIT |
| weasel | 1.0.1 | MIT |
| websockets | 17.4 | BSD-3-Clause |
| wrapt | 2.5.2 | BSD-2-Clause |

`pywebview`, `bottle`, `proxy-tools`, `pythonnet`, `clr-loader`: dodatek `desktop`
(okno aplikacji), licencje z PyPI. Pakiety tylko dla innych systemów (pyobjc, qtpy, uvloop)
nie trafiają do instalatora Windows.

## Pakiety npm (frontend, dołączane do zbudowanej aplikacji)

| Pakiet | Wersja | Licencja |
|---|---|---|
| @babel/runtime | 7.29.16 | MIT |
| @emotion/hash | 0.9.2 | MIT |
| @floating-ui/core | 1.8.0 | MIT |
| @floating-ui/devtools | 0.2.3 | MIT |
| @floating-ui/dom | 1.8.0 | MIT |
| @floating-ui/utils | 0.2.12 | MIT |
| @fluentui/keyboard-keys | 9.0.10 | MIT |
| @fluentui/priority-overflow | 9.4.4 | MIT |
| @fluentui/react-accordion | 9.12.6 | MIT |
| @fluentui/react-alert | 9.0.2-beta.1 | MIT |
| @fluentui/react-aria | 9.17.17 | MIT |
| @fluentui/react-avatar | 9.11.11 | MIT |
| @fluentui/react-badge | 9.5.9 | MIT |
| @fluentui/react-breadcrumb | 9.4.9 | MIT |
| @fluentui/react-button | 9.11.4 | MIT |
| @fluentui/react-card | 9.7.5 | MIT |
| @fluentui/react-carousel | 9.9.17 | MIT |
| @fluentui/react-checkbox | 9.6.7 | MIT |
| @fluentui/react-color-picker | 9.3.4 | MIT |
| @fluentui/react-combobox | 9.17.10 | MIT |
| @fluentui/react-components | 9.75.3 | MIT |
| @fluentui/react-context-selector | 9.2.22 | MIT |
| @fluentui/react-dialog | 9.18.7 | MIT |
| @fluentui/react-divider | 9.7.7 | MIT |
| @fluentui/react-drawer | 9.13.6 | MIT |
| @fluentui/react-field | 9.5.7 | MIT |
| @fluentui/react-icons | 2.0.347 | MIT |
| @fluentui/react-image | 9.4.7 | MIT |
| @fluentui/react-infobutton | 9.0.1-beta.1 | MIT |
| @fluentui/react-infolabel | 9.4.29 | MIT |
| @fluentui/react-input | 9.8.10 | MIT |
| @fluentui/react-jsx-runtime | 9.4.8 | MIT |
| @fluentui/react-label | 9.4.7 | MIT |
| @fluentui/react-link | 9.8.7 | MIT |
| @fluentui/react-list | 9.7.1 | MIT |
| @fluentui/react-menu | 9.25.10 | MIT |
| @fluentui/react-message-bar | 9.7.10 | MIT |
| @fluentui/react-motion | 9.16.6 | MIT |
| @fluentui/react-motion-components-preview | 0.15.11 | MIT |
| @fluentui/react-nav | 9.4.11 | MIT |
| @fluentui/react-overflow | 9.9.6 | MIT |
| @fluentui/react-persona | 9.7.13 | MIT |
| @fluentui/react-popover | 9.14.11 | MIT |
| @fluentui/react-portal | 9.8.18 | MIT |
| @fluentui/react-positioning | 9.23.5 | MIT |
| @fluentui/react-progress | 9.5.8 | MIT |
| @fluentui/react-provider | 9.22.24 | MIT |
| @fluentui/react-radio | 9.6.8 | MIT |
| @fluentui/react-rating | 9.4.9 | MIT |
| @fluentui/react-search | 9.4.10 | MIT |
| @fluentui/react-select | 9.5.9 | MIT |
| @fluentui/react-shared-contexts | 9.26.5 | MIT |
| @fluentui/react-skeleton | 9.7.8 | MIT |
| @fluentui/react-slider | 9.6.9 | MIT |
| @fluentui/react-spinbutton | 9.6.9 | MIT |
| @fluentui/react-spinner | 9.8.8 | MIT |
| @fluentui/react-swatch-picker | 9.6.4 | MIT |
| @fluentui/react-switch | 9.7.8 | MIT |
| @fluentui/react-table | 9.20.0 | MIT |
| @fluentui/react-tabs | 9.12.7 | MIT |
| @fluentui/react-tabster | 9.26.20 | MIT |
| @fluentui/react-tag-picker | 9.11.0 | MIT |
| @fluentui/react-tags | 9.9.10 | MIT |
| @fluentui/react-teaching-popover | 9.7.10 | MIT |
| @fluentui/react-text | 9.6.22 | MIT |
| @fluentui/react-textarea | 9.7.9 | MIT |
| @fluentui/react-theme | 9.2.3 | MIT |
| @fluentui/react-toast | 9.8.6 | MIT |
| @fluentui/react-toolbar | 9.8.8 | MIT |
| @fluentui/react-tooltip | 9.10.9 | MIT |
| @fluentui/react-tree | 9.17.2 | MIT |
| @fluentui/react-utilities | 9.27.1 | MIT |
| @fluentui/react-virtualizer | 9.0.0-alpha.116 | MIT |
| @fluentui/tokens | 1.0.0-alpha.25 | MIT |
| @griffel/core | 1.21.4 | MIT |
| @griffel/react | 1.7.8 | MIT |
| @griffel/style-types | 1.4.3 | MIT |
| @remix-run/router | 1.23.4 | MIT |
| @swc/helpers | 0.5.24 | Apache-2.0 |
| @types/prop-types | 15.7.15 | MIT |
| @types/react | 18.3.32 | MIT |
| csstype | 3.2.4 | MIT |
| embla-carousel | 8.6.0 | MIT |
| embla-carousel-autoplay | 8.6.0 | MIT |
| embla-carousel-fade | 8.6.0 | MIT |
| html-parse-stringify | 3.1.0 | MIT |
| i18next | 23.16.8 | MIT |
| js-tokens | 4.0.0 | MIT |
| keyborg | 3.498.0 | MIT |
| loose-envify | 1.4.0 | MIT |
| react | 18.3.1 | MIT |
| react-dom | 18.3.1 | MIT |
| react-i18next | 14.1.3 | MIT |
| react-router | 6.30.6 | MIT |
| react-router-dom | 6.30.6 | MIT |
| rtl-css-js | 1.16.1 | MIT |
| scheduler | 0.23.2 | MIT |
| scheduler | 0.28.0 | MIT |
| stylis | 4.4.0 | MIT |
| tabster | 8.8.1 | MIT |
| tslib | 2.9.1 | 0BSD |
| use-sync-external-store | 1.7.0 | MIT |
| void-elements | 3.1.0 | MIT |

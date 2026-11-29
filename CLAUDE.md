# Presidio Desktop – instrukcja dla Claude Code

Ten plik połóż w katalogu głównym nowego repozytorium jako `CLAUDE.md`. Claude Code czyta go na starcie każdej sesji.
Założenia oznaczone **[Z]** potwierdź lub popraw przed startem.

## Decyzje potwierdzone przez właściciela (28.11.2026)
- Interfejs: **polski domyślny**, angielski do wyboru w ustawieniach.
- Priorytetowe dane: **DOCX, PDF (tekstowe i skany), Excel, obrazy**.
- **Pełny offline**: żadnych połączeń sieciowych w czasie działania (poza LAN w trybie serwer). **Jedyny wyjątek** (decyzja właściciela 29.11.2026): sprawdzanie aktualizacji w GitHub Releases (`backend/app/updates/`): tylko `GET /repos/<repo>/releases/latest` bez tokenu i danych użytkownika, pobranie instalatora i `.sha256` na żądanie administratora; brak sieci = ciche pominięcie; wyłączane w Ustawieniach i na stałe przez `ANONIMIZATOR_UPDATE_CHECK=false` (instalator `/UPDATECHECK=0`). Adres repozytorium tylko w `Settings.update_repo`. Testy blokują całą sieć poza localhost (`block_network` w `backend/tests/conftest.py`).
- Logowanie w trybie serwer: **Active Directory**.
- **Projekt publiczny na licencji AGPL-3.0** (decyzja właściciela 29.11.2026, repozytorium https://github.com/wlado66/presidio-desktop). Wcześniej był przeznaczony tylko do użytku wewnętrznego. Licencja jest zgodna z PyMuPDF (AGPL-3.0) i polskim modelem spaCy (GPL-3.0); składniki i licencje w `THIRD_PARTY.md`.
- **Repozytorium jest publiczne**: żadnych prawdziwych danych osobowych ani danych identyfikujących konkretny urząd w kodzie, testach, dokumentacji, komunikatach commitów i opisach PR (tylko dane fikcyjne lub powszechne przykłady, np. Jan Kowalski, `example.com`, `urzad.local`). Próbki od użytkowników nigdy nie trafiają do repozytorium. Commity z adresem noreply GitHuba.
- **Oryginał nigdy nie jest zmieniany**: aplikacja tworzy osobny plik roboczy i osobny eksport zanonimizowanego pliku (szczegóły w sekcji „Pliki: oryginał, plik roboczy, eksport”).
- PDF po redakcji ma być **przeszukiwalny**: prawdziwa redakcja dla PDF tekstowych, zamalowanie + OCR dla skanów.

## Cel
Przyjazna aplikacja dla Windows 11 nad bibliotekami Presidio (https://github.com/data-privacy-stack/presidio, ≥ 2.2.366):
analyzer, anonymizer, image-redactor, structured. Dwa tryby z jednego instalatora:
- **Stanowisko**: backend na 127.0.0.1, natywne okno (pywebview + WebView2), bez logowania, w pełni offline.
- **Serwer**: ten sam backend jako usługa Windows, HTTPS w sieci LAN, logowanie i role, do ~10 jednoczesnych użytkowników.

## Stos technologiczny (nie zmieniaj bez pytania)
- Python 3.12, `uv` do zależności, FastAPI + uvicorn, Pydantic v2.
- Presidio jako biblioteki w procesie (`presidio-analyzer`, `presidio-anonymizer`, `presidio-image-redactor`, `presidio-structured`). Bez Dockera.
- Kolejka zadań: własna, stan w SQLite (tabela `jobs`), bez Redis/Celery. Tryb stanowisko: wątki w procesie (`backend/app/jobs/queue.py`, jeden silnik na proces). Tryb serwer (etap 6): `concurrent.futures.ProcessPoolExecutor` z silnikiem w każdym procesie roboczym.
- Baza: SQLite przez SQLAlchemy 2 + Alembic. Nigdy nie zapisuj treści dokumentów ani wykrytych wartości PII w bazie ani w logach.
- Frontend: React 18 + TypeScript + Vite + Fluent UI v9 (`@fluentui/react-components`), tryb jasny/ciemny wg systemu, i18n (`react-i18next`), domyślnie PL, EN do wyboru przez użytkownika (zapamiętane w profilu).
- Dokumenty: `python-docx`, `openpyxl`, `pdfplumber` (odczyt), `pikepdf` (składanie PDF), `extract-msg`/`email` dla .msg/.eml.
- Redakcja PDF: PyMuPDF (`add_redact_annot` + `apply_redactions`). Projekt jest na licencji AGPL-3.0 (29.11.2026), zgodnej z PyMuPDF; mimo to cały kod PyMuPDF trzymaj w jednym module `backend/app/documents/pdf_redact.py` za interfejsem, żeby dało się go wymienić. Nie dodawaj innych zależności AGPL/GPL (np. Ghostscript, ocrmypdf) ani zależności o licencji niezgodnej z AGPL-3.0 bez pytania; każdą nową zależność dopisz do `THIRD_PARTY.md`.
- OCR: Tesseract (UB Mannheim build) z `pol` i `eng`, ścieżka konfigurowalna.
- NLP: spaCy `pl_core_news_lg` i `en_core_web_lg` **[Z]**; Transformers/GLiNER jako opcja w ustawieniach.
- Auth (tryb serwer): Active Directory przez LDAPS (`ldap3`, bind na konto użytkownika), role mapowane z grup AD (np. `Presidio-Users`, `Presidio-Admins`, nazwy konfigurowalne). Sesje w ciasteczku HttpOnly + CSRF. Jedno lokalne konto awaryjne admina (argon2-cffi), domyślnie wyłączone. Logowanie zintegrowane Windows (Kerberos/SPNEGO, `pyspnego`) jako etap dodatkowy **[Z]**.
- Okno: `pywebview` (backend `edgechromium`), ikona w zasobniku (`pystray`).
- Usługa Windows: WinSW. Instalator: Inno Setup (skrypt w `installer/`), przenośny Python w paczce.
- Testy: pytest (backend), Vitest + Testing Library (frontend), Playwright (e2e). Lint: ruff, mypy, eslint, prettier.

## Struktura repozytorium
```
backend/app/        api/ (routery), core/ (config, security), engines/ (wrappery Presidio),
                    documents/ (ekstrakcja i składanie plików), recognizers/pl/, jobs/, db/
backend/tests/
frontend/src/       pages/, components/, api/ (klient generowany z OpenAPI), i18n/{pl,en}.json
desktop/            launcher pywebview + tray
installer/          Inno Setup, WinSW xml, skrypty budowania
docs/               instrukcja użytkownika (PL)
```

## Zasady pracy
- Jeden silnik `AnalyzerEngine` na proces roboczy, ładowany raz przy starcie (modele są ciężkie). Ładowanie leniwe z ekranem „Uruchamianie silnika…”.
- Każda funkcja Presidio musi mieć odpowiednik w UI; parametry z `AnalyzerEngine.analyze` (entities, score_threshold, context, allow_list + allow_list_match, ad_hoc_recognizers, return_decision_process, regex_flags) są dostępne w profilach.
- Operatory anonimizacji w UI: replace, redact, mask, hash, encrypt, keep, (custom tylko przez admina, jako zapisane reguły, nie dowolny kod), deanonymize/decrypt.
- **Offline**: zero wywołań do internetu. Ustaw `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, wyłącz telemetrię wszystkich bibliotek, modele i Tesseract tylko z paczki instalatora. Nie implementuj rozpoznawaczy chmurowych (Azure AI Language, AHDS, Document Intelligence, LangExtract/Azure OpenAI, operator AHDS surrogate). Frontend bez CDN i zewnętrznych fontów. Test w CI: backend uruchomiony z zablokowaną siecią przechodzi wszystkie testy.
- Presidio samo pobiera brakujące modele spaCy z internetu (`spacy.cli.download`). Przed utworzeniem silnika zawsze sprawdzaj modele (`ensure_spacy_models_installed` w `backend/app/engines/presidio_engine.py`) i zgłaszaj czytelny błąd zamiast pobierania.
- `EmailRecognizer` w Presidio używa `tldextract`, który domyślnie pobiera Public Suffix List z internetu. `enforce_offline()` podmienia go na wersję z listą wbudowaną; nie usuwaj tego.
- Testy rozpoznawaczy używają `BlankSpacyNlpEngine` (`backend/tests/conftest.py`): tokenizacja i lematy bez modeli, więc działają słowa kontekstowe. Nie pobieraj modeli w testach.
- Polskie modele spaCy używają etykiet `persName`, `placeName`, `geogName`, `orgName`, `date`, `time`; domyślne mapowanie Presidio ich nie zna. Utrzymuj `NER_ENTITY_MAPPING`.
- Klucze AES przechowuj w Windows DPAPI (`win32crypt`) lub Credential Managerze (`keyring`), nigdy w SQLite ani w plikach konfiguracyjnych.
- Pliki tymczasowe w katalogu z ACL tylko dla konta usługi; automatyczne czyszczenie po N godzinach (ustawienie, domyślnie 24h).
- Dziennik audytu: użytkownik, czas, nazwa pliku, typ operacji, liczby encji wg typu. Bez wartości.
- Ostrzeżenie w UI: automatyczne wykrywanie nie gwarantuje znalezienia wszystkich danych; zawsze ekran przeglądu przed eksportem.
- Wszystkie teksty UI przez i18n, żadnych napisów na sztywno.
- Przed każdym commitem: `uv run ruff check && uv run ruff format --check && uv run mypy && uv run pytest` oraz `npm run lint && npm test` w `frontend/`.
- Pytaj przed: zmianą stosu, dodaniem zależności z licencją copyleft, wysłaniem danych do jakiejkolwiek usługi zewnętrznej.

## Polskie rozpoznawacze (backend/app/recognizers/pl/)
Presidio ma dla PL tylko PESEL. Dopisz `PatternRecognizer`y z walidacją sum kontrolnych i słowami kontekstowymi:
NIP, REGON (9 i 14), numer dowodu osobistego, paszport, KRS, NRB/IBAN PL, telefon PL, kod pocztowy, nr rejestracyjny pojazdu, prawo jazdy.
Każdy z testami: poprawne, błędna suma kontrolna, kontekst podnoszący wynik.

## Pliki: oryginał, plik roboczy, eksport (decyzja właściciela 28.11.2026)
Dotyczy wszystkich etapów z plikami (dokumenty, PDF, obrazy, tabele, wsadowo).
- **Oryginał tylko do odczytu.** Otwieraj wyłącznie w trybie odczytu, nigdy nie zapisuj, nie przenoś, nie zmieniaj nazwy ani atrybutów. Przy wczytaniu licz SHA-256 i rozmiar; po eksporcie sprawdź ponownie, że się nie zmieniły (test obowiązkowy).
- **Plik roboczy.** Po wczytaniu aplikacja kopiuje oryginał do katalogu roboczego (`<data_dir>/robocze/<id>/`, ACL tylko dla użytkownika lub konta usługi) i pracuje wyłącznie na kopii. Obok zapisuje stan przeglądu `stan.json` (profil, wykrycia, ręczne poprawki, kto i kiedy) tak, żeby można było wrócić do pracy później. Plik roboczy zawiera dane osobowe: nie trafia do bazy ani logów, podlega retencji (domyślnie 24 h od ostatniej zmiany, ustawienie) i można go usunąć ręcznie. W trybie serwer każdy użytkownik widzi tylko swoje pliki robocze.
- **Eksport.** Zanonimizowany wynik to zawsze nowy plik w folderze wybranym przez użytkownika, z nazwą `<nazwa>_zanonimizowany.<rozszerzenie>`. Nigdy nie nadpisuj istniejącego pliku (dodaj ` (2)`, ` (3)`…) i odmów zapisu pod ścieżką oryginału. Eksport ma usunięte metadane. Opcjonalnie raport CSV obok (typy i liczby wykryć, bez wartości).
- **Wsadowo:** te same zasady, wyniki do osobnego folderu wyjściowego, który nie może być folderem źródłowym ani jego podfolderem.
- W UI pokazuj trzy pozycje wprost: „Oryginał (bez zmian)”, „Plik roboczy”, „Eksport”.

## Wymagania z 28.11.2026 (cz. 2): pliki ZIPX z Legislatora, przypis UDIP
### Pliki .zipx z Legislatora (etap 3b)
- Aplikacja przyjmuje archiwa `.zipx` eksportowane z Legislatora (pojedynczo i wsadowo). Rozpakowanie lokalne, bez zapisu poza katalogiem roboczym; ochrona przed zip-slip (ścieżki absolutne, `..`), bombami (limit rozmiaru po rozpakowaniu i liczby plików) i archiwami zagnieżdżonymi.
- Każdy obsługiwany plik w archiwum jest anonimizowany jak zwykły dokument; pliki nieobsługiwane są wymienione w raporcie (nie kopiujemy ich bez anonimizacji). Eksport: `<nazwa>_zanonimizowany.zipx` z zachowaną strukturą folderów i nazwami plików (nazwy też sprawdzane pod kątem PII).
- Próbka od właściciela (28.11.2026): zwykły ZIP (Deflate) z `akt.pdf`, `uzasadnienie.pdf`, `Zalacznik*.pdf`, `akt.xml` (EDAP + podpis XAdES), `metadane.xml` (NDAP, adresy i kontakty), `Content/LegalAct.dat` (pakiet DOCX z edytora), `Properties/*.xml` (m.in. loginy autora i edytującego). Próbki nie dodawaj do repozytorium.
- **Decyzja właściciela (28.11.2026): wynikiem anonimizacji paczki Legislatora są dokumenty do publikacji**, nie paczka .zipx: `<nazwa>_zanonimizowany.zip` z `akt.docx` (z LegalAct.dat) i PDF-ami (etap 4). Pliki techniczne i podpis pomijane. Kod: `backend/app/documents/zip_files.py` (`is_legislator`, `_legislator_role`), XML: `xml_files.py`.
- `zipfile` obsługuje deflate/bzip2/LZMA; Deflate64, PPMd i zstd wymagają dodatkowych bibliotek. **Przed implementacją ustal na przykładowym pliku od właściciela, jakie metody kompresji i jaka zawartość (DOCX, PDF, XML aktu?) są w tych archiwach.** Każda nowa zależność: sprawdź licencję (bez copyleft bez pytania).

### Przypis o wyłączeniu jawności (art. 8 ust. 5 UDIP), etap 3b
Ustawa z dnia 6 września 2001 r. o dostępie do informacji publicznej (Dz. U. z 2022 r. poz. 902 t.j.).
- Art. 8 ust. 5: „W przypadku wyłączenia jawności informacji publicznej (…) podaje się zakres wyłączenia, podstawę prawną wyłączenia jawności oraz wskazuje się organ lub osobę, które dokonały wyłączenia, a w przypadku, o którym mowa w art. 5 ust. 2, podmiot, w interesie którego dokonano wyłączenia jawności.”
- Podstawa (art. 5): ust. 2 – prywatność osoby fizycznej lub tajemnica przedsiębiorcy (domyślna); ust. 1 – informacje niejawne i inne tajemnice ustawowo chronione (do wyboru).
- Opcja przy eksporcie (pojedynczym i wsadowym, domyślnie wyłączona, zapamiętywana w ustawieniach użytkownika, tabela `user_preferences`): „Dodaj przypis o wyłączeniu jawności”. Urząd nie ma własnego szablonu (decyzja właściciela 28.11.2026): przypis zawiera **tylko podstawę prawną i imię i nazwisko osoby dokonującej wyłączenia**.
- Podstawa do wyboru z listy: art. 5 ust. 2 UDIP – prywatność osoby fizycznej (domyślna); art. 5 ust. 2 UDIP – tajemnica przedsiębiorcy; art. 5 ust. 1 UDIP – tajemnica ustawowo chroniona (pole na nazwę tajemnicy). Imię i nazwisko: domyślnie z ustawień użytkownika, w trybie serwer z AD; zawsze do poprawienia przed eksportem.
- Domyślna treść: „Wyłączenia jawności dokonał(a): {osoba}. Podstawa prawna: art. 5 ust. 2 ustawy z dnia 6 września 2001 r. o dostępie do informacji publicznej (Dz. U. z 2022 r. poz. 902) – prywatność osoby fizycznej.”
- **Przypis własny**: zamiast lub obok przypisu UDIP użytkownik może wpisać ręcznie inny przypis (np. dot. oświadczeń majątkowych, art. 24i ust. 1 ustawy o samorządzie gminnym). Treść wpisuje użytkownik, aplikacja nie dopisuje cytatów z ustaw. Przypisy własne można zapisać jako nazwane do ponownego użycia (tabela w bazie; treść przypisu nie jest daną osobową).
- Umieszczenie: DOCX – akapit na końcu dokumentu (mniejsza czcionka); XLSX – osobny arkusz „Wyłączenie jawności”; PDF – tekst na ostatniej stronie lub dodatkowa strona (etap 4); TXT – na końcu pliku; CSV – osobny plik `<nazwa>_wylaczenie_jawnosci.txt`, żeby nie psuć struktury; obrazy – plik tekstowy obok.
- Przypis nie zawiera żadnej zanonimizowanej wartości (test). Kontrola wycieków po eksporcie obejmuje też przypis.

## Ekrany
1. Pulpit – szybkie akcje, przeciągnij plik, ostatnie zadania, stan silnika.
2. Tekst – edytor + podgląd z kolorowym podświetleniem encji, szczegóły (wynik, wyjaśnienie), ręczne dodanie/usunięcie wykrycia, anonimizacja, kopiuj.
3. Dokumenty – priorytet: DOCX, PDF tekstowy, PDF skan (OCR `pol`+`eng`, automatyczne rozpoznanie czy strona ma warstwę tekstową), XLSX; dalej TXT, CSV, JSON, EML/MSG. Przegląd wykryć, eksport w tym samym formacie. DOCX: zamiana w runach z zachowaniem formatowania, także nagłówki, stopki, tabele, komentarze, metadane. PDF (decyzja właściciela: wynik ma pozostać przeszukiwalny): **PDF tekstowy** – prawdziwa redakcja, usuwany jest tylko tekst (i fragmenty obrazów/grafiki) pod polami redakcji, reszta strony zostaje zaznaczalna i przeszukiwalna. **Skan** – obraz strony zamalowany w miejscach PII, potem lokalny OCR Tesseract (wyjście `pdf` z warstwą tekstu) dodaje warstwę tekstu już bez danych osobowych. Strony mieszane obsługuj per strona. Zawsze: usuń metadane, załączniki, adnotacje, formularze, JavaScript i historię zmian (zapis bez trybu przyrostowego). Test obowiązkowy: po redakcji ekstrakcja tekstu z wyniku (pdfplumber) nie zawiera żadnej zredagowanej wartości. XLSX: wszystkie arkusze, komórki tekstowe, nazwy arkuszy i metadane.
4. Obrazy – PNG/JPG/TIFF/DICOM; ramki OCR, ręczna korekta prostokątów, kolor wypełnienia, weryfikacja DICOM.
5. Dane tabelaryczne – presidio-structured; automatyczne wykrycie kolumn, mapowanie kolumna → operator, podgląd przed/po.
6. Wsadowo – folder/wiele plików, profil, folder wyjściowy, postęp, raport CSV.
7. Deanonimizacja – tekst + klucz, tylko rola uprawniona.
8. Profile – nazwane zestawy ustawień (język, encje, próg, operator na encję, allow/deny list); import/eksport YAML.
9. Rozpoznawacze – wbudowane (włącz/wyłącz), kreator własnego (regex + kontekst + test na żywo), deny listy.
10. Ustawienia (admin) – silnik NLP, modele, OCR, mapowanie grup AD na role, retencja, HTTPS. Ustawienia użytkownika: język interfejsu (PL/EN), motyw.
11. Audyt i statystyki.
12. Pomoc.

## Etapy (realizuj po kolei, każdy kończy się działającą wersją i PR)
1. Szkielet: backend FastAPI + /health, frontend z nawigacją Fluent, launcher pywebview, CI.
2. Ekran Tekst + profile + polskie rozpoznawacze.
3. Dokumenty DOCX + XLSX (+ TXT/CSV) + kolejka zadań + wsadowo, z modelem oryginał / plik roboczy / eksport.
   3b. Archiwa .zipx z Legislatora + przypis o wyłączeniu jawności (art. 8 ust. 5 i art. 5 UDIP). PDF otrzymuje przypis w etapie 4.
4. PDF tekstowe i skany, obrazy (OCR). DICOM później, jeśli będzie potrzebny. Zrobione: `pdf_redact.py`, `ocr.py`, `image_files.py`; `presidio-image-redactor` i `pikepdf` jeszcze nieużyte (wystarcza PyMuPDF + pytesseract). Redakcja wg dokładnych zakresów (`write_spans`), propagacja powtórzeń wykrytych wartości (`propagate_detections` w `workspace/service.py`: ≥ 4 znaki, wielkość liter, próg 25% wykrytych wystąpień).
5. Dane tabelaryczne (structured), deanonimizacja. Zrobione: `backend/app/tables/` (presidio-structured, reguły kolumna → operator, podpowiedzi i wykluczenia z nagłówków), `backend/app/deanonymize/` (wyszukiwanie szyfrogramów base64url i `DeanonymizeEngine`), uprawnienie `deanonymize` w `api/deps.py` (tryb serwer: role AD w etapie 6).
6. Tryb serwerowy: usługa, HTTPS, logowanie AD (LDAPS + grupy → role), audyt. Zrobione: `backend/app/auth/` (ldap3, argon2, sesje w tabeli `sessions`, middleware z CSRF), `backend/app/audit/`, `installer/winsw/`, `backend/tests/load/`. Nadal wątki zamiast `ProcessPoolExecutor` i bez Kerberos/SPNEGO.
7. Instalator Inno Setup (wybór trybu, modeli, portu, konta admina), podpis, instrukcja użytkownika. Zrobione: `installer/build.ps1` (przenośny Python, koła win_amd64, modele, Tesseract, WinSW), `installer/anonimizator.iss` (konfiguracja w `anonimizator.env`, `ANONIMIZATOR_CONFIG`, skrót hasła przez `app.auth.hash_cli`), workflow `.github/workflows/installer.yml` (budowanie + cicha instalacja + test), `docs/` (instrukcje PL), `THIRD_PARTY.md`.

## Kryteria wydajności **[Z]**
- Tekst 5 000 znaków: analiza < 2 s na stanowisku 8 GB RAM.
- Serwer 16 GB RAM, 4 procesy robocze: 10 użytkowników równocześnie bez błędów (test obciążeniowy `locust` w `backend/tests/load/`).

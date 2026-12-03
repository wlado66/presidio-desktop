# Anonimizator

Przyjazna aplikacja dla Windows 11 do wykrywania i anonimizacji danych osobowych,
zbudowana na bibliotekach [Presidio](https://github.com/data-privacy-stack/presidio).
Działa w pełni offline, na pojedynczym stanowisku lub jako serwer dla ok. 10 użytkowników
(jedyne opcjonalne połączenie: sprawdzanie aktualizacji w GitHub Releases).

Projekt open source na licencji [GNU AGPL-3.0](LICENSE); licencje składników: [THIRD_PARTY.md](THIRD_PARTY.md).
Przeznaczony m.in. dla urzędów i instytucji publikujących dokumenty (BIP, udostępnianie informacji publicznej).

Plan, decyzje i zasady pracy: [CLAUDE.md](CLAUDE.md).

## Aktualizacje z GitHub Releases

- Przy starcie (w tle) backend pyta `api.github.com` o najnowsze wydanie (`backend/app/updates/service.py`), porównuje wersję semver z `app.__version__` i pokazuje administratorowi komunikat z listą zmian. Brak sieci albo błąd GitHuba: ciche pominięcie. Wysyłane jest wyłącznie zapytanie o wersję.
- „Pobierz i zainstaluj”: instalator i plik `.sha256` z wydania (tylko adresy `github.com` / `*.githubusercontent.com`), porównanie SHA-256, przy niezgodności przerwanie. Stanowisko: instrukcja SmartScreen, zamknięcie okna i uruchomienie instalatora (`desktop/launcher.py`, ponowna kontrola sumy). Serwer: instalator zapisany w katalogu danych, komunikat tylko dla `Presidio-Admins`.
- Instalator rozpoznaje aktualizację i nie nadpisuje `anonimizator.env` ani danych (CI sprawdza to w workflow „Instalator”).
- Lista zmian: [CHANGELOG.md](CHANGELOG.md). Wydanie: tag `vX.Y.Z` uruchamia `.github/workflows/release.yml` (budowanie, SHA-256, publikacja). Opis: [docs/instalacja-administrator.md](docs/instalacja-administrator.md), „Wydanie nowej wersji”.

## Po etapie 7: przegląd wykryć (PR #9)

- **Lista wykryć z polami wyboru** na ekranach Tekst i Dokumenty (wspólny komponent `DetectionTable`): przy każdym wykryciu checkbox (domyślnie zaznaczony), typ, fragment, miejsce (strona, akapit, arkusz) i pewność. Filtr „Typ danych”, „Zaznacz wszystkie” / „Odznacz wszystkie” (dla wszystkich typów albo wybranego w filtrze) i licznik zaznaczonych.
- Odznaczone wykrycie zostaje na liście (pole `excluded` w `stan.json`), ale **nie jest anonimizowane**. Eksport (DOCX, XLSX, PDF tekstowy i skan, zipx, także z przypisem) obejmuje tylko zaznaczone wykrycia i ręczne dodatki. W podglądzie odznaczone są przekreślone.
- Wybór zostaje po przełączeniu pliku i po odświeżeniu okna. Wsad nie analizuje od nowa pliku już przejrzanego tym samym profilem.
- Liczniki wykryć i dziennik audytu liczą tylko zaznaczone wykrycia.
- API: `PUT /api/documents/{id}/selection` (`{"included": true|false, "entity_types": [...] | null}`), pole `excluded` w wykryciach (`/api/documents/{id}/detections`, `/api/text/anonymize`).

## Etap 7 (instalator Windows, instrukcje)

- **Instalator Inno Setup** (`installer/anonimizator.iss`) budowany skryptem `installer/build.ps1`: przenośny Python 3.12, koła zależności dla Windows x64, modele spaCy, Tesseract OCR (UB Mannheim) z językiem polskim, WinSW. Pobieranie tylko przy budowaniu; zainstalowana aplikacja działa offline.
- Kreator: składniki (model polski zawsze, angielski i OCR opcjonalnie), **tryb** stanowisko / serwer, port i certyfikat TLS, Active Directory (adres, domena, DN, CA, grupy ról), opcjonalne konto awaryjne administratora (hasło zapisywane tylko jako skrót argon2). Polski i angielski kreator. Cicha instalacja z parametrami (`/MODE=server /PORT=… /LDAPURL=…`).
- Tryb serwer: usługa Windows (WinSW, konto `LocalService`), katalog danych `%ProgramData%\Anonimizator` z uprawnieniami tylko dla administratorów i usługi, reguła zapory, konfiguracja w `anonimizator.env` (`ANONIMIZATOR_CONFIG`).
- Opcjonalny podpis kodu (`-SignThumbprint`, signtool z Windows SDK). Suma SHA-256 obok instalatora.
- CI „Instalator” (Windows): budowanie, cicha instalacja, Tesseract `pol`, start aplikacji z paczki i analiza tekstu, deinstalacja.
- Instrukcje: [docs/instrukcja-uzytkownika.md](docs/instrukcja-uzytkownika.md), [docs/instalacja-administrator.md](docs/instalacja-administrator.md); ekran **Pomoc** w aplikacji. Licencja: [GNU AGPL-3.0](LICENSE). Licencje składników: [THIRD_PARTY.md](THIRD_PARTY.md).

## Etap 6 (tryb serwerowy)

- **Logowanie przez Active Directory** (LDAPS albo LDAP + StartTLS, bind na konto użytkownika, bez konta technicznego). Role z grup AD, także zagnieżdżonych: `Presidio-Users` (anonimizacja), `Presidio-Admins` (profile, przypisy, dziennik), `Presidio-Deanonymize` (deanonimizacja). Nazwy grup konfigurowalne. Imię i nazwisko z AD jest domyślną osobą w przypisie UDIP.
- **Sesje**: losowy token w ciasteczku `HttpOnly; Secure; SameSite=Strict`, w bazie tylko skrót SHA-256, ważność 8 h od ostatniej aktywności. Token CSRF w nagłówku `X-CSRF-Token` dla każdej zmiany. Po 5 nieudanych logowaniach w 15 minut kolejne są odrzucane.
- **Awaryjne konto administratora** (domyślnie wyłączone): hasło jako skrót argon2 w `ANONIMIZATOR_LOCAL_ADMIN_HASH`, skrót generuje `anonimizator-server hash-password`.
- **Izolacja**: każdy użytkownik widzi tylko swoje pliki robocze, zadania i wyniki wsadowe. Ścieżki na dysku serwera (otwieranie z folderu, zapis do folderu) są tylko w trybie stanowiskowym.
- **HTTPS** wymagany (uvicorn z certyfikatem PEM, nagłówek HSTS), nagłówki bezpieczeństwa (CSP, X-Frame-Options, nosniff) w obu trybach. Bez certyfikatu i konfiguracji logowania serwer nie wystartuje. Tryb stanowiskowy odmawia startu poza 127.0.0.1.
- **Tryb stanowiskowy: tylko okno aplikacji ma dostęp do API.** Launcher tworzy w pamięci jednorazowy token wejścia, okno wymienia go na ciasteczko `HttpOnly; SameSite=Strict` z osobnym sekretem. Backend sprawdza też nagłówki `Host` (`127.0.0.1:<port>`, ochrona przed DNS rebinding) i `Origin` (żądania zmieniające dane). Strony WWW i inni użytkownicy komputera nie mają dostępu (`backend/app/auth/station.py`).
- **Pliki od użytkowników**: limity archiwów ZIP/ZIPX/DOCX/XLSX przed rozpakowaniem (bomby ZIP, `backend/app/documents/archive_limits.py`), XML bez encji zewnętrznych i DTD (XXE), wzorce regex administratora sprawdzane pod kątem ReDoS (`backend/app/core/regex_safety.py`).
- **Bez danych osobowych w dzienniku i bazie**: tracebacki bez treści komunikatów wyjątków, w tabeli zadań i raportach tylko komunikaty aplikacji (`backend/app/core/safe_errors.py`). Testy: `backend/tests/test_security_*.py`.
- **CI**: `pip-audit` i `npm audit` (zależności), CodeQL (Python, TypeScript, workflowy).
- **Dziennik audytu** i ekran „Dziennik i statystyki” (administrator): użytkownik, czas, nazwa pliku, operacja, liczby wykryć wg typu, bez wartości. Statystyki z 30 dni.
- **Usługa Windows**: `installer/winsw/Anonimizator.xml` (WinSW), start `python -m app.server`.
- **Test obciążeniowy**: `backend/tests/load/locustfile.py` (10 użytkowników, tekst 5 000 znaków), uruchamiany ręcznie przeciw serwerowi.
- Do zrobienia później: procesy robocze (`ProcessPoolExecutor`) zamiast wątków, logowanie zintegrowane Windows (Kerberos).

## Etap 5 (dane tabelaryczne, deanonimizacja)

- Ekran **Dane tabelaryczne** (CSV, XLSX, wszystkie arkusze): wykrywanie kolumn z danymi osobowymi przez `presidio-structured` (`PandasAnalysisBuilder` z parametrami profilu, próbka 300 wierszy). Do tego podpowiedzi z nagłówków („PESEL”, „Nazwisko”, „Telefon”…). Kolumny z nagłówkiem danych jawnych („Znak sprawy”, „Data wpływu”, „Kwota”) nie są proponowane.
- Mapowanie kolumna → typ danych → operator (zamiana, maskowanie, skrót, szyfrowanie, usunięcie), podgląd przed/po na pierwszych 20 wierszach. Anonimizacja (`StructuredEngine`) obejmuje całą zawartość wybranych kolumn; nagłówki i pozostałe kolumny bez zmian, XLSX zachowuje formatowanie, CSV separator i kodowanie. Usuwane są komentarze i metadane.
- Ten sam model oryginał / plik roboczy / eksport, kontrola wycieków i przypis o wyłączeniu jawności. Reguły kolumn zapisywane w `stan.json`, wynik zadania w bazie bez wartości.
- Ekran **Deanonimizacja**: tekst + klucz AES. Aplikacja znajduje w tekście szyfrogramy operatora „szyfrowanie” i odszyfrowuje je (`DeanonymizeEngine`). Uprawnienie `deanonymize`: w trybie stanowiskowym zawsze, w trybie serwerowym z ról AD (etap 6; do tego czasu niedostępne).
- API: `/api/tables/{id}` (`/analyze`, `/rules`, `/preview`, `/export`), `/api/deanonymize`, `/api/permissions`.

## Etap 4 (PDF tekstowe i skany, obrazy)

- **PDF tekstowy**: prawdziwa redakcja (PyMuPDF), usuwany jest tylko tekst i fragmenty obrazów/grafiki pod polami redakcji; reszta strony pozostaje zaznaczalna i przeszukiwalna. Test obowiązkowy: pdfplumber nie znajduje w wyniku żadnej zredagowanej wartości.
- **Skan PDF**: rozpoznanie per strona (strona bez warstwy tekstowej = skan), OCR Tesseract `pol+eng`, zamalowanie PII na obrazie strony i nowa warstwa tekstu z OCR już bez danych osobowych. Strony mieszane obsługiwane osobno. Warstwę OCR dostaje każda strona skanu, także bez redakcji; jej tekst przechodzi kontrolę wykryć (`workspace/ocr_check.py`), a wykrycia spoza przeglądu wstrzymują eksport (409) i trafiają do przeglądu. Strony z warstwą tekstu nie przechodzą ponownie OCR.
- Zawsze usuwane: metadane, załączniki, adnotacje, formularze, JavaScript; zapis bez trybu przyrostowego. Przypis o wyłączeniu jawności na końcu ostatniej strony albo na nowej stronie.
- **Obrazy** PNG/JPG/TIFF/BMP: OCR, czarne prostokąty w miejscach PII, zapis bez EXIF.
- Paczki Legislatora: eksport zawiera teraz także PDF-y (akt, uzasadnienie, załączniki).
- Redakcja korzysta z dokładnych zakresów wykryć; inne wystąpienia wykrytej wartości w pliku są dodawane jako „Powtórzenie w pliku” (wartość ≥ 4 znaki, wielkość liter ma znaczenie; pomijane, gdy wartość wykryto w mniej niż 25% wystąpień).
- Nowy wbudowany profil **„Akty prawne”** (do publikacji w BIP): osoby i identyfikatory, bez adresów, dat i nazw instytucji.
- Brak Tesseracta: ekran Dokumenty pokazuje ostrzeżenie, PDF tekstowe działają dalej. Ograniczenia: obrazy osadzone w PDF tekstowym nie są OCR-owane; DICOM później.

## Etap 3b (przypis o wyłączeniu jawności, archiwa ZIP/ZIPX)

- **Przypis przy eksporcie** (pojedynczym i wsadowym, domyślnie wyłączony): osoba dokonująca wyłączenia + podstawa prawna (art. 5 ust. 2 UDIP – prywatność / tajemnica przedsiębiorcy, art. 5 ust. 1 – tajemnica ustawowa), zgodnie z art. 8 ust. 5. Opcjonalny przypis własny wpisany ręcznie (np. art. 24i ust. 1 ustawy o samorządzie gminnym), z możliwością zapisania pod nazwą. Ustawienia przypisu zapamiętywane dla użytkownika.
- Miejsce przypisu: DOCX – akapity na końcu, XLSX – arkusz „Wyłączenie jawności”, TXT – koniec pliku, CSV – osobny plik `<nazwa>_wylaczenie_jawnosci.txt`. Kontrola wycieków liczy przypis osobno.
- **Paczki .zipx z Legislatora** (sprawdzone na próbce od właściciela): eksport to `<nazwa>_zanonimizowany.zip` z dokumentami do publikacji – akt z edytora (`Content/LegalAct.dat`) jako `akt.docx`, w etapie 4 także PDF-y (akt, uzasadnienie, załączniki). Pliki techniczne (akt.xml, metadane.xml, Properties/…) i podpis XAdES są pomijane.
- **Inne archiwa .zip/.zipx**: każdy obsługiwany plik w środku anonimizowany, nazwy plików też; pliki nieobsługiwane pomijane i wymienione w uwagach. Metody kompresji: bez kompresji, Deflate, BZIP2, LZMA.
- **XML** (np. akt.xml w standardzie EDAP): tekst elementów i atrybuty opisowe (np. imię i nazwisko w `<podpis>`), podpis elektroniczny usuwany.
- API: `/api/preferences/note`, `/api/notes/preview`, `/api/footnotes`; pole `note` w eksporcie i `/api/batch`.

## Etap 3 (dokumenty, kolejka zadań, wsadowo)

- Ekran **Dokumenty**: DOCX, XLSX, TXT, CSV. Wczytanie (przeciągnij, wybierz albo w oknie aplikacji z dysku), wykrycie danych, przegląd fragmentów z ręcznymi poprawkami, eksport w tym samym formacie.
- Model **oryginał / plik roboczy / eksport**: oryginał tylko do odczytu (SHA-256 przy wczytaniu i po eksporcie), praca na kopii w `<data_dir>\robocze\<id>\` ze stanem przeglądu `stan.json`, retencja 24 h, eksport jako nowy plik `<nazwa>_zanonimizowany.<ext>` (bez nadpisywania, odmowa zapisu pod ścieżką oryginału), usunięte metadane, kontrola czy w eksporcie nie zostały wykryte wartości.
- DOCX: treść, tabele, nagłówki, stopki, komentarze, przypisy; zamiana w runach z zachowaniem formatowania; śledzone zmiany są akceptowane przed anonimizacją, autorzy i właściwości usuwane.
- XLSX: wszystkie arkusze, komórki tekstowe i liczbowe (np. PESEL zapisany jako liczba), komentarze, nazwy arkuszy, właściwości skoroszytu. Formuły nie są zmieniane.
- Ekran **Przetwarzanie wsadowe**: wiele plików lub folder, profil, folder wyjściowy (nie może być źródłowym) albo ZIP do pobrania, postęp, raport CSV bez wartości.
- Kolejka zadań: wątki w procesie + stan w tabeli `jobs` (SQLite). W trybie serwer (etap 6) procesy robocze.
- API: `/api/documents` (upload, open-path, analyze, detections, selection, export), `/api/jobs/{id}`, `/api/batch`.

## Etap 2 (tekst, profile, polskie rozpoznawacze)

- Ekran **Tekst**: wykrywanie danych osobowych, kolorowe podświetlenie, szczegóły wykrycia (rozpoznawacz, wzorzec, wzmocnienie kontekstem, suma kontrolna), usuwanie fałszywych trafień (później także odznaczanie, zob. „Po etapie 7”), ręczne dodawanie fragmentów, anonimizacja i kopiowanie wyniku.
- Ekran **Profile**: 4 profile wbudowane (tylko do odczytu), własne profile z wyborem typów danych, progiem pewności, operatorem domyślnym i operatorami dla typów, listą dozwolonych i zakazanych słów, słowami kontekstowymi; import i eksport YAML.
- **Polskie rozpoznawacze** (`backend/app/recognizers/pl`): NIP, REGON, dowód osobisty, paszport, NRB, KRS, kod pocztowy, nr rejestracyjny, prawo jazdy, telefon PL (obok PESEL z Presidio).
- API: `/api/profiles` (CRUD, `/import`, `/{id}/export`), `/api/entities`, `/api/text/analyze`, `/api/text/anonymize`.
- Baza SQLite w `%LOCALAPPDATA%\Anonimizator` (migracje Alembic przy starcie).

## Etap 1 (szkielet)

- Backend FastAPI (`backend/app`): `/api/health`, `/api/engine/status`, `/api/engine/start`,
  dokumentacja API pod `/api/docs`. Silnik Presidio ładuje się w tle po starcie.
- Frontend React + Fluent UI v9 (`frontend/`): nawigacja po wszystkich ekranach z planu,
  interfejs po polsku z przełączeniem na angielski, motyw jasny/ciemny wg systemu.
- Tryb stanowiskowy (`desktop/launcher.py`): backend na 127.0.0.1 + okno WebView2.

## Uruchomienie (deweloperskie)

Wymagania: Python 3.12, [uv](https://docs.astral.sh/uv/), Node.js 22.

```powershell
uv sync --extra desktop
# modele językowe (jednorazowo, w instalatorze będą dołączone):
uv run python -m spacy download pl_core_news_lg; uv run python -m spacy download en_core_web_lg

cd frontend; npm ci; npm run build; cd ..

uv run anonimizator          # okno aplikacji (tryb stanowiskowy)
uv run anonimizator-server   # sam serwer: http://127.0.0.1:8765
```

Podczas pracy nad interfejsem: `uv run anonimizator-server` oraz `npm run dev` w `frontend/`
(Vite przekierowuje `/api` do backendu). Uwaga: `anonimizator-server` w trybie stanowiskowym
nie ma ochrony z launchera (brak tokenu okna), więc API jest otwarte dla procesów lokalnych;
używaj go tylko do pracy nad kodem.

## Testy i lint

```powershell
uv run ruff check .; uv run ruff format --check .; uv run mypy; uv run pytest
cd frontend; npm run lint; npm test
```

## Ustawienia (zmienne środowiskowe)

| Zmienna | Domyślnie | Opis |
|---|---|---|
| `ANONIMIZATOR_MODE` | `station` | `station` albo `server` |
| `ANONIMIZATOR_HOST` / `ANONIMIZATOR_PORT` | `127.0.0.1` / `8765` | adres serwera |
| `ANONIMIZATOR_LANGUAGES` | `["pl","en"]` | języki analizowanych danych |
| `ANONIMIZATOR_NLP_CONFIG_FILE` | – | własny YAML silnika NLP Presidio |
| `ANONIMIZATOR_PRELOAD_ENGINE` | `true` | ładowanie silnika przy starcie |
| `ANONIMIZATOR_DATA_DIR` | `%LOCALAPPDATA%\Anonimizator` | katalog bazy danych i plików roboczych |
| `ANONIMIZATOR_RETENTION_HOURS` | `24` | po ilu godzinach bez zmian usuwać pliki robocze |
| `ANONIMIZATOR_MAX_UPLOAD_MB` | `100` | maksymalny rozmiar wgrywanego pliku |
| `ANONIMIZATOR_TESSERACT_CMD` | – (z `PATH`) | ścieżka do `tesseract.exe` (np. `C:\Program Files\Tesseract-OCR\tesseract.exe`) |
| `ANONIMIZATOR_OCR_LANGUAGES` | `pol+eng` | języki OCR Tesseracta |
| `ANONIMIZATOR_OCR_DPI` | `300` | rozdzielczość renderowania skanów do OCR |
| `ANONIMIZATOR_UPDATE_CHECK` | `true` | sprawdzanie aktualizacji w GitHub Releases; `false` = wyłączone na stałe (instalator `/UPDATECHECK=0`) |
| `ANONIMIZATOR_UPDATE_REPO` | `wlado66/presidio-desktop` | repozytorium z wydaniami (jedyne miejsce z adresem) |
| `ANONIMIZATOR_SSL_CERTFILE` / `ANONIMIZATOR_SSL_KEYFILE` | – | certyfikat i klucz HTTPS (PEM), wymagane w trybie serwerowym |
| `ANONIMIZATOR_ALLOW_HTTP` | `false` | tryb serwerowy bez HTTPS (tylko testy) |
| `ANONIMIZATOR_LDAP_URL` | – | np. `ldaps://dc01.urzad.local` |
| `ANONIMIZATOR_LDAP_DOMAIN` | – | sufiks UPN, np. `urzad.local` |
| `ANONIMIZATOR_LDAP_BASE_DN` | – | np. `DC=urzad,DC=local` |
| `ANONIMIZATOR_LDAP_CA_FILE` | – | certyfikat CA kontrolera domeny (PEM) |
| `ANONIMIZATOR_GROUP_USERS` / `_ADMINS` / `_DEANONYMIZE` | `Presidio-Users` / `Presidio-Admins` / `Presidio-Deanonymize` | grupy AD → role |
| `ANONIMIZATOR_LOCAL_ADMIN_USER` / `_HASH` | `admin-awaryjny` / – | konto awaryjne (skrót argon2) |
| `ANONIMIZATOR_SESSION_HOURS` | `8` | ważność sesji od ostatniej aktywności |

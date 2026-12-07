# Anonimizator – instalacja i administracja

Dokument dla administratora IT. Instrukcja dla pracowników: [instrukcja-uzytkownika.md](instrukcja-uzytkownika.md).

## 1. Wymagania

- Windows 11 albo Windows Server 2019 lub nowszy, 64-bit.
- Stanowisko: 8 GB RAM, ok. 3 GB miejsca na dysku. Okno aplikacji korzysta z Microsoft Edge WebView2
  (jest w Windows 11 domyślnie).
- Serwer (do ok. 10 jednoczesnych użytkowników): 16 GB RAM, 4 rdzenie, certyfikat TLS serwera,
  kontroler domeny dostępny po LDAPS (port 636) albo LDAP z StartTLS (389).
- Aplikacja nie potrzebuje internetu. Wszystkie modele językowe i Tesseract OCR są w instalatorze.
  Jedyne połączenie z internetem to opcjonalne sprawdzanie aktualizacji (rozdział 8), które można
  wyłączyć parametrem instalacji `/UPDATECHECK=0`.

## 2. Budowanie instalatora

Na komputerze budującym (Windows, z internetem) potrzebne są: `uv`, Node.js 22, Inno Setup 6, 7-Zip (rozpakowanie Tesseracta), a do
podpisu `signtool.exe` z Windows SDK. Z katalogu repozytorium:

```powershell
powershell -ExecutionPolicy Bypass -File installer\build.ps1
```

Skrypt pobiera przenośny Python 3.12, koła zależności dla Windows x64, modele spaCy
(`pl_core_news_lg`, `en_core_web_lg`), WinSW i Tesseract (UB Mannheim) z danymi `pol`, buduje frontend,
sprawdza import modułów w przenośnym Pythonie i kompiluje instalator. Wynik:
`installer\build\wynik\Anonimizator-<wersja>-instalator.exe` oraz plik `.sha256` z sumą kontrolną.

Przydatne parametry:

| Parametr | Znaczenie |
|---|---|
| `-Models pl_core_news_lg` | Tylko model polski (mniejszy instalator). |
| `-Compression lzma2/fast` | Szybsza kompresja (np. do testów). |
| `-SkipTesseract` | Bez OCR (skany i obrazy nie będą odczytywane). |
| `-TesseractUrl <adres>` | Stały instalator Tesseracta (domyślnie najnowsze wydanie UB Mannheim). |
| `-SkipFrontend` | Użyj gotowego `frontend\dist`. |
| `-SignThumbprint <SHA-1>` | Podpis instalatora, deinstalatora i plików certyfikatem do podpisywania kodu (albo zmienna `SIGN_CERT_THUMBPRINT`). Znacznik czasu: `-TimestampUrl`. |

Bez podpisu Windows SmartScreen ostrzega przy uruchomieniu instalatora. Do użytku w urzędzie wystarczy
certyfikat z firmowego urzędu certyfikacji (zaufany przez GPO). Instalator jest też budowany w CI
(GitHub Actions, workflow „Instalator”) i tam testowany cichą instalacją i aktualizacją.

### Wydanie nowej wersji

Wydania są publikowane w GitHub Releases repozytorium `wlado66/presidio-desktop`; z nich korzysta
automatyczna aktualizacja w aplikacji. Wersje według semver (`MAJOR.MINOR.PATCH`).

1. Na gałęzi z PR podnieś numer wersji we wszystkich miejscach, na tę samą wartość (testy
   `test_app_version_matches_pyproject` i `test_versions_consistent_across_repository` pilnują zgodności):
   - `pyproject.toml`: `version = "1.2.0"` i `uv.lock` (sekcja `name = "anonimizator"`; najprościej
     `uv lock` po zmianie `pyproject.toml`),
   - `backend/app/__init__.py`: `__version__ = "1.2.0"`,
   - `frontend/package.json` i `frontend/package-lock.json` (najprościej
     `npm version 1.2.0 --no-git-tag-version` w `frontend/`).
2. Dopisz na górze `CHANGELOG.md` sekcję `## [1.2.0] - RRRR-MM-DD` z krótką listą zmian po polsku.
   Ta sekcja staje się opisem wydania i jest pokazywana w aplikacji w komunikacie o aktualizacji
   (bez niej workflow przerywa wydanie przed budowaniem).
3. Otwórz PR, scal go do `main` i poczekaj, aż CI przejdzie.
4. Utwórz i wypchnij tag z prefiksem `v` (dwie komendy na aktualnym `main`):

   ```bash
   git checkout main && git pull
   git tag v1.2.0
   git push origin v1.2.0
   ```

5. Workflow „Wydanie” (`.github/workflows/release.yml`) sprawdza, że tag, `pyproject.toml`,
   `__version__` i `frontend/package.json` mają tę samą wersję i że jest wpis w `CHANGELOG.md`, buduje
   pełny instalator (modele PL i EN, Tesseract), sprawdza limit 2 GiB na plik wydania, liczy SHA-256,
   sprawdza cichą instalację i publikuje wydanie o nazwie z tagu (`v1.2.0`) z dwoma plikami:
   `Anonimizator-1.2.0-instalator.exe` i `Anonimizator-1.2.0-instalator.exe.sha256`
   (format `<suma>  <nazwa pliku>`, jak `sha256sum`). Budowanie trwa ok. godziny.
6. Sprawdź wydanie na stronie Releases. Wydania oznaczone jako „pre-release” i szkice nie są
   proponowane do aktualizacji.

Publikuje wyłącznie workflow „Wydanie”. Workflow „Instalator” uruchamia się przy tagu tylko jako
dodatkowy test (paczka z samym modelem polskim) i niczego nie publikuje. Jeśli publikacja się nie
powiodła albo trzeba podmienić pliki istniejącego wydania, uruchom „Wydanie” ręcznie (Actions →
Wydanie → Run workflow) z polem `tag`, np. `v1.3.0`: workflow zbuduje instalator z tego tagu,
podmieni pliki `.exe` i `.sha256` oraz ustawi opis z `CHANGELOG.md`.

Nazw plików nie zmieniaj ręcznie: aplikacja szuka instalatora `Anonimizator-<wersja>-instalator.exe`
z wersją równą tagowi i pliku `<nazwa instalatora>.sha256` obok niego. Wydanie bez pliku `.sha256`
nie zostanie zainstalowane.

Podpis kodu: w workflow jest przygotowany, wyłączony krok „Certyfikat do podpisu kodu”. Aby go włączyć,
dodaj sekrety repozytorium `SIGN_PFX_BASE64` (certyfikat `.pfx` w base64) i `SIGN_PFX_PASSWORD`,
zmień w tym kroku `if: false` na `if: true` i zapewnij `signtool.exe` (Windows SDK) na maszynie CI.
Wtedy `build.ps1` podpisze instalator i deinstalator, a ostrzeżenie SmartScreen zniknie po zbudowaniu
reputacji certyfikatu.

## 3. Instalacja

Uruchom instalator jako administrator. Kreator najpierw pokazuje licencję GNU AGPL-3.0 (tekst
oficjalny, po angielsku), którą trzeba zaakceptować, a potem pyta o:

1. **Składniki**: aplikacja i model polski (zawsze), model angielski, Tesseract OCR.
2. **Tryb**:
   - **Stanowisko** – aplikacja w oknie na tym komputerze, tylko dla zalogowanego użytkownika,
     bez logowania, dostępna wyłącznie pod 127.0.0.1. Skrót w menu Start i na pulpicie.
   - **Serwer** – usługa Windows dostępna w sieci przez HTTPS, logowanie kontami AD.
3. Tylko serwer: **port i certyfikat** (pliki PEM: certyfikat z łańcuchem i klucz prywatny, bez hasła),
   **Active Directory** (adres, domena, DN bazowy, certyfikat CA kontrolera domeny, nazwy grup) oraz
   opcjonalne **awaryjne konto administratora** (login i hasło, min. 12 znaków).

### Instalacja bez kreatora (Intune, GPO, skrypt)

Instalacja z `/VERYSILENT` (albo `/SILENT`) pomija ekran licencji. Licencja GNU AGPL-3.0 obowiązuje
tak samo, jej tekst jest w `LICENSE.txt` w katalogu programu.

```bat
Anonimizator-<wersja>-instalator.exe /VERYSILENT /SUPPRESSMSGBOXES /MODE=station
```

```bat
Anonimizator-<wersja>-instalator.exe /VERYSILENT /SUPPRESSMSGBOXES /MODE=server /PORT=8443 ^
  /CERT=C:\certy\serwer.crt /KEY=C:\certy\serwer.key ^
  /LDAPURL=ldaps://dc01.urzad.local /DOMAIN=urzad.local /BASEDN=DC=urzad,DC=local ^
  /LDAPCA=C:\certy\ca.crt /GROUPUSERS=Presidio-Users /GROUPADMINS=Presidio-Admins ^
  /GROUPDEANON=Presidio-Deanonymize
```

Wybór składników: `/COMPONENTS="main,pl,ocr"` (bez modelu angielskiego). Dziennik instalacji:
`/LOG=C:\Temp\anonimizator-instalacja.log`. W cichej instalacji konto awaryjne nie jest tworzone
(patrz rozdział 6).

## 4. Pliki i katalogi

| Co | Stanowisko | Serwer |
|---|---|---|
| Program | `C:\Program Files\Anonimizator` | to samo |
| Konfiguracja | `C:\Program Files\Anonimizator\anonimizator.env` | `C:\ProgramData\Anonimizator\anonimizator.env` |
| Dane (baza, pliki robocze) | `%LOCALAPPDATA%\Anonimizator` każdego użytkownika | `C:\ProgramData\Anonimizator` |
| Certyfikaty | – | `C:\ProgramData\Anonimizator\tls\` (kopie wskazanych plików) |
| Logi usługi | – | `C:\ProgramData\Anonimizator\logi\` |

Katalog danych serwera ma uprawnienia tylko dla Administratorów, SYSTEM i konta usługi
(`NT AUTHORITY\LocalService`). Pliki robocze zawierają dane osobowe i są usuwane automatycznie po 24 h
od ostatniej zmiany. Baza i logi nie zawierają treści dokumentów ani wykrytych wartości.

### Plik konfiguracji

Plik `anonimizator.env` (format `NAZWA=wartość`, UTF-8) zapisuje instalator. Zmiany wymagają ponownego
uruchomienia aplikacji albo usługi. Najważniejsze ustawienia:

| Ustawienie | Domyślnie | Opis |
|---|---|---|
| `ANONIMIZATOR_MODE` | `station` | `station` albo `server` |
| `ANONIMIZATOR_HOST`, `ANONIMIZATOR_PORT` | `127.0.0.1`, `8765` | Adres i port nasłuchu (serwer: `0.0.0.0`, port z kreatora) |
| `ANONIMIZATOR_DATA_DIR` | patrz tabela wyżej | Katalog danych |
| `ANONIMIZATOR_RETENTION_HOURS` | `24` | Retencja plików roboczych |
| `ANONIMIZATOR_MAX_UPLOAD_MB` | `100` | Największy przyjmowany plik |
| `ANONIMIZATOR_LANGUAGES` | `["pl","en"]` | Języki analizy (wg zainstalowanych modeli) |
| `ANONIMIZATOR_TESSERACT_CMD` | z instalatora | Ścieżka do `tesseract.exe` |
| `ANONIMIZATOR_SSL_CERTFILE`, `ANONIMIZATOR_SSL_KEYFILE` | – | Certyfikat i klucz (PEM) |
| `ANONIMIZATOR_LDAP_URL`, `_LDAP_DOMAIN`, `_LDAP_BASE_DN`, `_LDAP_CA_FILE` | – | Active Directory |
| `ANONIMIZATOR_GROUP_USERS`, `_GROUP_ADMINS`, `_GROUP_DEANONYMIZE` | `Presidio-Users`, `Presidio-Admins`, `Presidio-Deanonymize` | Grupy AD → role |
| `ANONIMIZATOR_LOCAL_ADMIN_USER`, `_LOCAL_ADMIN_HASH` | wyłączone | Konto awaryjne |
| `ANONIMIZATOR_SESSION_HOURS` | `8` | Ważność sesji od ostatniej aktywności |
| `ANONIMIZATOR_UPDATE_CHECK` | `true` | Sprawdzanie aktualizacji (GitHub Releases); `false` = wyłączone na stałe (rozdział 8) |
| `ANONIMIZATOR_UPDATE_REPO` | `wlado66/presidio-desktop` | Repozytorium z wydaniami |

Inne położenie pliku można wskazać zmienną środowiskową `ANONIMIZATOR_CONFIG`. Zmienne środowiskowe
mają pierwszeństwo przed plikiem.

## 5. Active Directory i role

Aplikacja loguje się do AD kontem użytkownika (`login@domena`), bez konta technicznego, i odczytuje jego
grupy, także zagnieżdżone. Połączenie jest zawsze szyfrowane: `ldaps://` albo `ldap://` ze StartTLS.
Certyfikat CA kontrolera domeny (PEM) wskaż w kreatorze, jeśli nie jest w magazynie zaufanych.

Utwórz w AD grupy (nazwy można zmienić w konfiguracji):

| Grupa | Uprawnienia |
|---|---|
| `Presidio-Users` | Anonimizacja tekstu, dokumentów, tabel, przetwarzanie wsadowe |
| `Presidio-Admins` | Jak wyżej oraz profile, przypisy zapisane, dziennik i statystyki |
| `Presidio-Deanonymize` | Dodatkowo ekran deanonimizacji |

Osoba spoza tych grup nie zaloguje się. Imię i nazwisko z AD (`displayName`) jest domyślną osobą
w przypisie o wyłączeniu jawności. Po 5 nieudanych logowaniach w ciągu 15 minut kolejne próby dla
danego loginu są odrzucane.

## 6. Awaryjne konto administratora

Na wypadek niedostępności AD. Domyślnie wyłączone; włącza je kreator (strona „Konto awaryjne”).
Ręcznie: zapisz hasło (min. 12 znaków) w pliku tymczasowym i wygeneruj skrót:

```bat
cd "C:\Program Files\Anonimizator"
python\python.exe -m app.auth.hash_cli C:\Temp\haslo.txt C:\Temp\skrot.txt
```

Wpisz zawartość `skrot.txt` jako `ANONIMIZATOR_LOCAL_ADMIN_HASH='<skrót>'` (w apostrofach, bo skrót
zawiera znaki `$`) oraz login jako `ANONIMIZATOR_LOCAL_ADMIN_USER`, usuń oba pliki tymczasowe i uruchom
ponownie usługę. Hasło nie jest nigdzie zapisywane, tylko skrót argon2.

## 7. Usługa Windows (tryb serwer)

Usługa „Anonimizator (serwer)” (`Anonimizator`) startuje automatycznie z opóźnieniem i jest ponownie
uruchamiana po awarii. Działa na koncie `LocalService`. Instalator dodaje regułę zapory „Anonimizator”
(TCP, port z kreatora, profile domenowy i prywatny).

```bat
sc query Anonimizator
"C:\Program Files\Anonimizator\service\AnonimizatorService.exe" restart
```

Po starcie usługa ładuje modele (do minuty). Stan: `https://<serwer>:<port>/api/health`.
Bez certyfikatu albo konfiguracji logowania usługa nie wystartuje; przyczyna jest w
`C:\ProgramData\Anonimizator\logi\`.

Wymiana certyfikatu: podmień pliki w `C:\ProgramData\Anonimizator\tls\` (te same nazwy) i uruchom usługę
ponownie.

## 8. Aktualizacja i odinstalowanie

### Automatyczne sprawdzanie aktualizacji

Przy starcie aplikacja (w tle) pyta GitHub o najnowsze wydanie repozytorium
`wlado66/presidio-desktop` (`GET https://api.github.com/repos/wlado66/presidio-desktop/releases/latest`,
bez tokenu). To jedyne połączenie z internetem w czasie działania. Nie są wysyłane żadne dokumenty,
wykryte dane, nazwy plików ani dane użytkownika; GitHub widzi tylko adres IP i stały nagłówek
`User-Agent: presidio-desktop-updater`. Bez internetu albo przy błędzie GitHuba sprawdzenie jest po
cichu pomijane, a aplikacja działa normalnie.

Komunikat „Dostępna aktualizacja X.Y.Z” (z listą zmian) widzi tylko administrator: na stanowisku
użytkownik lokalny, w trybie serwer członkowie grupy `Presidio-Admins`. „Pobierz i zainstaluj” pobiera
instalator i plik `.sha256` z wydania i porównuje sumę SHA-256. Jeśli suma się nie zgadza albo pliku
`.sha256` brakuje, pobrany plik jest usuwany, a aktualizacja przerwana. Pobrane pliki trafiają do
`<katalog danych>\aktualizacje\`.

- **Stanowisko**: po pobraniu aplikacja pokazuje, co kliknąć w oknie SmartScreen (instalator nie ma
  jeszcze podpisu cyfrowego: „Więcej informacji”, potem „Uruchom mimo to”), zamyka się i uruchamia
  instalator. Windows poprosi o uprawnienia administratora.
- **Serwer**: instalator jest zapisywany na serwerze (`C:\ProgramData\Anonimizator\aktualizacje\`),
  a aplikacja pokazuje jego ścieżkę. Uruchom go na serwerze jako administrator.

Wyłączenie: w aplikacji Ustawienia → Aktualizacje → „Sprawdzaj aktualizacje” (ustawienie całej
instalacji). Administrator może wyłączyć sprawdzanie na stałe w konfiguracji:
`ANONIMIZATOR_UPDATE_CHECK=false`, w instalacji cichej parametrem `/UPDATECHECK=0` (Intune, GPO;
`/UPDATECHECK=1` włącza z powrotem). Przełącznik w aplikacji jest wtedy nieaktywny.

```bat
Anonimizator-<wersja>-instalator.exe /VERYSILENT /SUPPRESSMSGBOXES /MODE=station /UPDATECHECK=0
```

### Aktualizacja instalatorem

Uruchom nowszy instalator na istniejącej instalacji (z aplikacji, ręcznie albo cicho). Instalator
rozpoznaje aktualizację po istniejącym pliku konfiguracji i:

- **nie zmienia** `anonimizator.env` (poza listą języków i ścieżką Tesseracta, które wynikają z wybranych
  składników, oraz ewentualnym `/UPDATECHECK`); strony trybu, sieci, Active Directory i konta
  awaryjnego są pomijane, ręczne zmiany w pliku zostają;
- **nie dotyka** danych: `%LOCALAPPDATA%\Anonimizator` (stanowisko) i `C:\ProgramData\Anonimizator`
  (serwer) z bazą (profile, przypisy własne, ustawienia, dziennik audytu), plikami roboczymi i
  certyfikatami. Aplikacja nie przechowuje kluczy deanonimizacji (użytkownik podaje je przy eksporcie
  i deanonimizacji), więc aktualizacja ich nie dotyczy;
- w trybie serwer zatrzymuje usługę przed podmianą plików i uruchamia ją ponownie.

Ponowną konfigurację od zera (np. zmiana trybu albo AD) wymusza parametr `/RECONFIGURE=1`.
CI sprawdza przy każdej zmianie instalatora, że aktualizacja zachowuje dane i ręczne zmiany konfiguracji.

Odinstalowanie (Ustawienia → Aplikacje) zatrzymuje i usuwa usługę, regułę zapory, plik konfiguracji
stanowiska i program. Katalog danych `C:\ProgramData\Anonimizator` (serwer) oraz
`%LOCALAPPDATA%\Anonimizator` (stanowisko) zostają; usuń je ręcznie, jeśli nie są już potrzebne.

## 9. Test obciążeniowy

`backend\tests\load\locustfile.py` symuluje 10 użytkowników analizujących tekst o długości 5 000 znaków.
Uruchamiany ręcznie na komputerze z Pythonem i `locust`, przeciw działającemu serwerowi (opis w pliku).

## 10. Licencje

Anonimizator jest udostępniany na licencji GNU AGPL-3.0 (`LICENSE.txt` w katalogu programu).
Lista składników i licencji: `THIRD_PARTY.md`. PyMuPDF (AGPL-3.0) i polski model spaCy (GPL-3.0)
są zgodne z AGPL-3.0. Udostępniając zmienioną wersję użytkownikom przez sieć (tryb serwer), trzeba
im też udostępnić jej kod źródłowy (art. 13 AGPL-3.0).

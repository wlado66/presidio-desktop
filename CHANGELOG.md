# Lista zmian

Format: każda wersja ma sekcję `## [X.Y.Z] - RRRR-MM-DD`. Treść sekcji staje się opisem wydania
w GitHub Releases i jest pokazywana w aplikacji w komunikacie o aktualizacji.

## [Niewydane]

- Nowy ekran **Rozpoznawacze** (wcześniej zaślepka „Ta funkcja pojawi się w kolejnym etapie”):
  włączanie i wyłączanie rozpoznawaczy wbudowanych oraz kreator własnych (wzorce z pewnością, słowa
  zawsze wykrywane, słowa kontekstowe, rozróżnianie wielkości liter) z testem na żywo. Ustawienia
  dotyczą całej aplikacji; w trybie serwerowym zmienia je administrator. Własne typy danych pojawiają
  się w profilach. API: `/api/recognizers` (lista, `builtin/{nazwa}`, `custom`, `test`), tabele
  `custom_recognizers` i `disabled_recognizers` (migracja 0005).
- Błędy walidacji z serwera (422) są pokazywane czytelnym komunikatem zamiast „HTTP 422”.
- Nowy ekran **Obrazy** (JPG, PNG, TIFF, BMP): otwieranie i przeciąganie plików, wybór profilu,
  oryginał obok podglądu wyniku z zakrytymi danymi, lista wykryć z typem i pewnością (odznaczanie,
  kliknięcie podświetla miejsce na obrazie), ręczne prostokąty do zakrycia, eksport do nowego pliku.
  Korzysta z istniejącej obsługi obrazów (OCR Tesseract pol+eng, offline).
- Podgląd wyniku obrazu bez eksportu: `GET /api/documents/{id}/pages/{n}/preview`.
- Odwracalne zakrycie na obrazach: przy operatorze „Szyfrowanie (odwracalne)” oryginalne piksele
  zakrytych miejsc są szyfrowane kluczem (AES-GCM) i zapisywane obok eksportu w pliku
  `…_szyfrogram.json`. Ekran Deanonimizacja przywraca je (sekcja „Obraz”); miejsca zakryte innymi
  operatorami pozostają zamalowane.
- Deanonimizacja plików (sekcja „Plik”, zastępuje sekcję „Obraz”): DOCX, XLSX, TXT i CSV są
  odszyfrowywane na miejscu (DOCX z zachowaniem formatowania), PDF i obrazy z plikiem
  `…_szyfrogram.json`. Wynik to nowy plik `<nazwa>_odszyfrowany.<rozszerzenie>`.
- Odwracalne szyfrowanie w PDF: szyfrogram nie mieści się w polu redakcji, więc strony z danymi
  zaszyfrowanymi trafiają (zaszyfrowane AES-GCM, zakryte tylko w miejscach innych operatorów) do pliku
  `…_szyfrogram.json` obok eksportu; przywrócenie podmienia te strony. Szyfrogram powstaje po
  dopisaniu przypisu, więc pasuje do pliku z przypisem.
- API: `POST /api/deanonymize/file` (plik, opcjonalnie `data` z szyfrogramem, klucz) zastępuje
  `POST /api/deanonymize/image`; nagłówek `X-Restored-Count`.

## [1.1.1] - 2026-12-01

Poprawka ręcznej korekty wykryć.

- Naprawiono zaznaczanie tekstu myszą w oknie aplikacji. Na ekranie Dokumenty (sekcja „Fragmenty
  z wykryciami”) i w innych podglądach znów działa menu podręczne „Anonimizuj jako…” po kliknięciu
  prawym przyciskiem lub Shift+F10, a z nim Cofnij i Ponów.
- Testy end-to-end ekranu Dokumenty: zaznaczenie i dodanie ręcznego wykrycia, menu podświetlenia
  (usuń, zmień typ, popraw zakres), kosz w tabeli oraz Cofnij/Ponów.

## [1.1.0] - 2026-11-30

Ręczna korekta wykryć i nowe rozpoznawacze.

- Ręczna korekta wykryć w podglądzie (Tekst, Dokumenty, Dane tabelaryczne): menu podręczne
  „Anonimizuj jako…” (także wszystkie wystąpienia), usuwanie, zmiana typu i zakresu, „Usuń wszystkie
  takie same”, „Dodaj do profilu” (zawsze anonimizuj / ignoruj).
- Cofnij/Ponów (Ctrl+Z / Ctrl+Y) dla wszystkich ręcznych zmian.
- PDF i obrazy: podgląd stron, zaznaczanie prostokątów do zaczernienia i usuwanie błędnych ramek.
- Ręczne zmiany w dzienniku audytu (kto, co, kiedy, liczby wg typu – bez treści) i w pliku roboczym.
- Nowe rozpoznawacze: loginy komunikatorów (Skype `live:`, Telegram…), numer karty ze spacjami,
  data ważności i CVV, numer PWZ, legitymacja, księga SOR, identyfikator biometryczny, numer seryjny
  urządzenia, identyfikator sesji/cookie, identyfikator Google Analytics, klucze i odciski SSH,
  współrzędne GPS (para w całości), login AD w całości, numery aktów (np. `DE-BE-2019-4412`).
- Dane szczególnej kategorii (art. 9 RODO) jako osobna grupa w profilu, domyślnie włączona.
- PESEL, dowód, paszport i karta z błędną sumą kontrolną: wykrycie niepewne zamiast pominięcia.
- Mniej fałszywych trafień: skróty („S.A.”, „dr n. med.”) nie są osobą ani miejscem, fragmenty
  numerów (rok w numerze aktu, części identyfikatora GA jako telefon) nie są osobnymi wykryciami.

## [1.0.1] - 2026-11-30

Poprawka błędu.

- Naprawiono zawieszanie się aplikacji na ekranie „Sprawdzanie sesji…” zaraz po uruchomieniu
  (okno „Nie odpowiada”).
- Jeśli usługa aplikacji nie odpowie w ciągu 20 sekund, zamiast niekończącego się oczekiwania
  pojawia się komunikat z instrukcją i przyciskiem „Spróbuj ponownie”.
- Aplikacja zapisuje dziennik techniczny do pliku `%LOCALAPPDATA%\Anonimizator\logi\anonimizator.log`
  (bez treści dokumentów i wykrytych danych), żeby łatwiej było zdiagnozować problemy.

## [1.0.0] - 2026-11-30

Pierwsze wydanie publiczne.

- Wykrywanie i anonimizacja danych osobowych w tekście, na bazie bibliotek Presidio, z polskimi
  rozpoznawaczami: PESEL, NIP, REGON, dowód osobisty, paszport, KRS, rachunek bankowy (NRB/IBAN),
  telefon, kod pocztowy, numer rejestracyjny, prawo jazdy.
- Dokumenty: DOCX, XLSX, TXT, CSV, PDF tekstowe (prawdziwa redakcja, wynik przeszukiwalny), skany PDF
  i obrazy (zamalowanie i OCR Tesseract `pol`+`eng`), paczki `.zipx` z Legislatora.
- Przegląd wykryć przed eksportem: zaznaczanie i odznaczanie, ręczne dodawanie fragmentów.
- Oryginał nigdy nie jest zmieniany: praca na pliku roboczym, eksport do osobnego pliku
  `<nazwa>_zanonimizowany` bez metadanych, opcjonalny raport CSV.
- Przypis o wyłączeniu jawności (art. 5 i art. 8 ust. 5 UDIP) lub własny przypis przy eksporcie.
- Praca wsadowa na folderach, dane tabelaryczne (kolumna → operator), deanonimizacja (szyfrowanie AES).
- Profile ustawień (import/eksport YAML), własne rozpoznawacze i listy wykluczeń.
- Dwa tryby z jednego instalatora: stanowisko (w pełni offline) i serwer w sieci LAN
  (HTTPS, logowanie Active Directory, role, dziennik audytu).
- Interfejs po polsku i angielsku, motyw jasny i ciemny.
- Automatyczne sprawdzanie aktualizacji w GitHub Releases (można wyłączyć), z kontrolą sumy SHA-256.

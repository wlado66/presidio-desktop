# Lista zmian

Format: każda wersja ma sekcję `## [X.Y.Z] - RRRR-MM-DD`. Treść sekcji staje się opisem wydania
w GitHub Releases i jest pokazywana w aplikacji w komunikacie o aktualizacji.

## [1.3.1] - 2026-12-08

Poprawka czarnego zacienienia w dokumentach Word i Excel.

- **Czarne zacienienie bez „?” w Wordzie**: zakryte dane są zastępowane spacjami niełamiącymi
  na czarnym tle zamiast znaków „█”, których brakowało w czcionce wielu dokumentów (Word pokazywał
  w ich miejscu „?” w ramce). Spacje niełamiące wyświetla każda czcionka, a Word nie zwija ich
  i nie łamie na nich wiersza, więc zaczernienie zachowuje długość.
  - **DOCX**: czarne cieniowanie i czarna czcionka, czcionka dokumentu bez zmian; spacje
    niełamiące, które były w oryginale, zostają bez zaczernienia.
  - **Excel**: komórka z zakrytymi danymi dostaje czarne wypełnienie; gdy zakryto tylko fragment
    komórki, pozostały tekst ma białą czcionkę.
  - **TXT, CSV, XML**: spacje niełamiące (format nie ma koloru).
  - **PDF i obrazy** bez zmian (czarne prostokąty).

## [1.3.0] - 2026-12-07

Nowy sposób anonimizacji przy eksporcie: czarne zacienienie.

- **Sposób anonimizacji: Etykiety / Czarne zacienienie** na ekranach Dokumenty i Wsadowo. Domyślnie
  zostają etykiety (np. `<PERSON>`). Czarne zacienienie zastępuje dane znakami „█” na czarnym tle,
  jak ręczne zaczernienie na papierze, a oryginalny tekst jest usuwany z pliku. Aplikacja zapamiętuje
  wybór w ustawieniach użytkownika.
  - **PDF z warstwą tekstu**: czarne pola bez etykiety, tekst pod nimi jest trwale usuwany.
  - **PDF ze skanem i obrazy**: zamalowanie na czarno, warstwa OCR bez zakrytych danych.
  - **DOCX**: znaki „█” z czarnym tłem i czarną czcionką, także w nagłówkach, stopkach, przypisach
    i komentarzach; reszta formatowania zostaje.
  - **Excel**: komórka zakryta w całości dostaje czarne wypełnienie, fragment komórki – czarne znaki „█”.
  - **Paczki z Legislatora**: ten sam tryb dla dokumentów wynikowych.
- **Długość zacienienia** w Ustawieniach: taka jak oryginał albo zawsze stała (np. 8 znaków), żeby
  nie zdradzać długości ukrytego tekstu.
- Przypis o wyłączeniu jawności (art. 8 ust. 5 UDIP) działa tak samo w obu trybach. Dziennik audytu
  zapisuje, którego sposobu użyto, a plik roboczy – co zakryto (oryginał pozostaje bez zmian).
- Instalator pobiera Tesseract ze stałego adresu i sprawdza jego sumę SHA-256.

## [1.2.1] - 2026-12-03

Wydanie z poprawkami bezpieczeństwa. Zalecana aktualizacja dla wszystkich instalacji.

- **Ochrona lokalnej usługi na stanowisku**: z usługi aplikacji korzysta tylko jej okno. Strony WWW
  otwarte w przeglądarce i inni użytkownicy tego samego komputera nie mają już dostępu do plików
  roboczych ani do otwierania plików z dysku.
- **Ochrona przed spreparowanymi plikami**: DOCX i XLSX (a także pakiet DOCX w paczce Legislatora)
  są sprawdzane przed otwarciem, więc plik, który po rozpakowaniu zająłby gigabajty („bomba ZIP”),
  jest odrzucany z czytelnym komunikatem.
- **Uszkodzony plik nie zostawia kopii roboczej**: po błędzie odczytu XLSX lub DOCX kopia z danymi
  jest od razu usuwana (wcześniej mogła zostać na dysku).
- **Wyrażenia regularne sprawdzane pod kątem wydajności**: własne rozpoznawacze, test na żywo
  i lista dozwolona w trybie „regex” odrzucają wzorce, które na długim tekście blokowałyby analizę.
  Import profilu YAML odrzuca aliasy.
- **Dziennik i baza bez danych z dokumentów**: dziennik techniczny zapisuje przebieg błędu bez treści
  komunikatów, a do bazy i raportów trafiają tylko komunikaty aplikacji. Szczegółowe komunikaty
  biblioteki Presidio (ze słowami z tekstu) są wyłączone na stałe.
- **Aktualizacja bibliotek interfejsu** z poprawkami bezpieczeństwa (react-router 7, i18next 27).

## [1.2.0] - 2026-12-03

Nowe ekrany Obrazy i Rozpoznawacze oraz deanonimizacja całych plików.

- Nowy ekran **Rozpoznawacze**: włączanie i wyłączanie rozpoznawaczy wbudowanych oraz kreator
  własnych (np. dla znaku sprawy): wzorce z pewnością, słowa zawsze wykrywane, słowa kontekstowe,
  rozróżnianie wielkości liter i test na żywo. Ustawienia dotyczą całej aplikacji (w trybie
  serwerowym zmienia je administrator), a własne typy danych pojawiają się w profilach.
- Nowy ekran **Obrazy** (JPG, PNG, TIFF, BMP): oryginał obok podglądu wyniku z zakrytymi danymi,
  lista wykryć z podświetleniem miejsca na obrazie, odznaczanie wykryć, ręczne prostokąty do
  zakrycia i eksport do nowego pliku.
- **Szyfrowanie (odwracalne) w obrazach i PDF**: zaszyfrowane miejsca są zapisywane kluczem w pliku
  `…_szyfrogram.json` obok eksportu. Miejsca zakryte innym sposobem pozostają zakryte na stałe.
- **Deanonimizacja plików** (ekran Deanonimizacja, sekcja „Plik”): DOCX, XLSX, TXT i CSV są
  odszyfrowywane bezpośrednio (DOCX z zachowaniem formatowania), PDF i obrazy razem z plikiem
  `…_szyfrogram.json`. Wynik to nowy plik `<nazwa>_odszyfrowany.<rozszerzenie>`.
- Czytelniejsze komunikaty błędów przy niepoprawnych danych w formularzach.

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

# Anonimizator – instrukcja użytkownika

Anonimizator wyszukuje dane osobowe w tekstach i plikach (imiona i nazwiska, PESEL, NIP, REGON, numery
dokumentów, rachunków, telefonów, adresy e-mail, adresy) i przygotowuje wersję zanonimizowaną, np. do
publikacji w BIP albo do udostępnienia informacji publicznej.

Aplikacja działa w pełni na Twoim komputerze albo na serwerze w sieci lokalnej. Działa bez internetu
i nie wysyła nigdzie dokumentów. Jedyne połączenie z internetem to sprawdzenie, czy jest nowsza wersja
(tylko numer wersji, można je wyłączyć; rozdział 9).

> **Ważne.** Automatyczne wykrywanie nie gwarantuje znalezienia wszystkich danych. Zawsze przejrzyj
> wykrycia przed eksportem i przeczytaj wynik przed publikacją.

## 1. Uruchomienie

- **Stanowisko** (aplikacja na Twoim komputerze): uruchom „Anonimizator” z menu Start albo z pulpitu.
  Przy pierwszym uruchomieniu silnik ładuje modele językowe, co trwa do około minuty (komunikat
  „Uruchamianie silnika…”).
- **Serwer** (aplikacja w sieci lokalnej, np. urzędu): otwórz w przeglądarce Edge adres podany przez administratora,
  np. `https://anonimizator.urzad.local:8443/`, i zaloguj się kontem domenowym (tym samym co do Windows).
  Sesja wygasa po 8 godzinach bezczynności. Po pracy kliknij „Wyloguj”.

Język interfejsu (polski / angielski) zmienisz przełącznikiem w prawym górnym rogu.

## 2. Oryginał, plik roboczy, eksport

Każdy plik ma w aplikacji trzy postacie, pokazane na ekranie wprost:

| Pozycja | Co to jest |
|---|---|
| **Oryginał (bez zmian)** | Twój plik. Aplikacja tylko go czyta i nigdy go nie zmienia. Po eksporcie sprawdza sumą kontrolną SHA-256, że oryginał jest nienaruszony. |
| **Plik roboczy** | Kopia, na której aplikacja pracuje, razem z zapisanym przeglądem (wykrycia, Twoje poprawki). Możesz przerwać pracę i wrócić później. Zawiera dane osobowe, dlatego jest usuwany automatycznie po 24 godzinach od ostatniej zmiany; możesz go też usunąć ręcznie. |
| **Eksport** | Nowy plik `<nazwa>_zanonimizowany.<rozszerzenie>`. Nigdy nie nadpisuje istniejącego pliku (dostaje dopisek „(2)”, „(3)”…). Ma usunięte metadane (autor, komentarze, historia zmian). |

Po eksporcie aplikacja pokazuje wynik kontroli: czy oryginał jest bez zmian i czy w wyniku nie zostały
wykryte wartości („wycieki”). Jeśli kontrola znajdzie wyciek, popraw przegląd i wyeksportuj ponownie.

## 3. Profile anonimizacji

Profil to zestaw ustawień: jakie dane wyszukiwać, z jaką pewnością (próg), jak je anonimizować, lista
wyrazów dozwolonych (nigdy nie anonimizowanych, np. nazwa urzędu) i zabronionych (zawsze
anonimizowanych). Wbudowane profile:

- **Domyślny** – wszystkie rodzaje danych.
- **Akty prawne** – do publikacji aktów w BIP: osoby i identyfikatory, bez adresów, dat i nazw instytucji.

Sposoby anonimizacji:

| Sposób | Przykład dla „Jan Kowalski” |
|---|---|
| Zamiana na etykietę | `<PERSON>` albo własny tekst, np. `[osoba]` |
| Usunięcie | (pusto) |
| Maskowanie | `Jan K*******` |
| Skrót (hash) | `a3f1…` – ten sam tekst daje zawsze ten sam skrót |
| Szyfrowanie (odwracalne) | ciąg znaków, który da się odszyfrować kluczem (rozdział 8) |
| Pozostaw bez zmian | `Jan Kowalski` |

Profile tworzy i zmienia administrator. W trybie stanowiskowym robisz to sam na ekranie „Profile
anonimizacji”. Profile można eksportować i importować jako pliki YAML.

**Dane szczególnej kategorii (art. 9 RODO)** – zdrowie (choroby, leki, kody ICD-10, grupa krwi, wzrost
i waga), wyznanie, przynależność związkowa i partyjna, orientacja seksualna – są w profilu osobną
grupą, domyślnie włączoną. Wykrycia z tej grupy sprawdź w przeglądzie: samo słowo (np. nazwa choroby
w akcie prawnym) nie zawsze dotyczy konkretnej osoby.

**Wykrycia niepewne.** Numer o poprawnym formacie, ale z błędną sumą kontrolną (PESEL, dowód
osobisty, paszport, karta płatnicza) jest zgłaszany z niższą pewnością i opisem „Niepoprawna suma
kontrolna”, gdy obok jest słowo podpowiadające (np. „PESEL:”). Taki numer to często literówka
w piśmie, więc warto go zanonimizować.

## 3a. Rozpoznawacze

Rozpoznawacze to reguły, które wykrywają dane osobowe (np. PESEL, NIP, adres e-mail, a osoby, miejsca
i organizacje wykrywa model językowy). Ustawienia na ekranie **Rozpoznawacze** dotyczą całej aplikacji
i wszystkich profili. W trybie serwerowym zmienia je tylko administrator; pozostali mogą je przeglądać
i testować.

- **Rozpoznawacze wbudowane** – lista z typami danych, językiem i rodzajem (wzorzec albo model
  językowy). Przełącznik „Włączony” wyłącza rozpoznawacz w każdym profilu, np. gdy w Twoich
  dokumentach daje dużo fałszywych trafień. Wyłączenie modelu językowego (SpacyRecognizer) wyłącza
  wykrywanie osób, miejsc i organizacji, więc rób to tylko świadomie. Żeby pominąć typ danych tylko
  w jednym profilu, odznacz go w profilu (rozdział 3).
- **Własne rozpoznawacze** – „Nowy rozpoznawacz” otwiera kreator:
  - **Typ danych**: nowy, np. `NR_SPRAWY`, albo istniejący, np. `PL_PESEL` (dodatkowy wzorzec).
    Nowy typ jest wykrywany w każdym profilu i pojawia się w profilach na liście typów (operator
    anonimizacji ustawisz jak dla innych typów). Rozpoznawacz dla typu istniejącego działa tylko
    w profilach, które ten typ wykrywają.
  - **Wzorce** – wyrażenia regularne z pewnością od 0,01 do 1, np. `\bSO\.\d{4}\.\d+\.\d{4}\b`
    dla znaku sprawy. Niepewnym wzorcom daj niski wynik (np. 0,4): **słowa kontekstowe** (np. „sprawa”,
    „znak”) w pobliżu podnoszą pewność.
  - **Słowa zawsze wykrywane** – lista wyrażeń (jedno w wierszu) wykrywanych z pewnością 100%.
  - **Rozróżniaj wielkie i małe litery** – domyślnie wielkość liter nie ma znaczenia.
  - **Test na żywo** – wpisz przykładowy tekst; wynik (podświetlenie, pewność, wzorzec, słowo
    kontekstowe) odświeża się przy każdej zmianie. Testowy tekst nie jest nigdzie zapisywany.

Zbyt ogólny wzorzec (np. `\d+`) zgłosi wiele fałszywych trafień, a bardzo złożony może spowolnić
analizę dużych dokumentów; zawsze sprawdź go w teście na żywo. Zmiany rozpoznawaczy są zapisywane
w dzienniku (bez treści wzorców).

## 4. Tekst

1. Wklej tekst na ekranie **Tekst** i wybierz profil.
2. Kliknij „Wykryj dane osobowe”. Wykryte dane są podświetlone kolorami; po kliknięciu widać rodzaj danych i pewność.
3. Na liście wykryć odznacz błędne wykrycia (zostają na liście, ale nie są anonimizowane) albo usuń je
   ikoną kosza. Pominięty fragment zaznacz myszą w podglądzie i kliknij prawym przyciskiem (albo
   Shift+F10): „Anonimizuj jako…” albo „Anonimizuj wszystkie wystąpienia jako…” (rozdział 5.1).
4. Kliknij „Anonimizuj” i skopiuj wynik.

## 5. Dokumenty

Obsługiwane pliki: DOCX, XLSX, PDF (tekstowe i skany), obrazy PNG/JPG/TIFF/BMP, TXT, CSV, XML,
archiwa ZIP oraz paczki `.zipx` z Legislatora.

1. Przeciągnij plik na ekran **Dokumenty** albo wybierz go z dysku.
2. Wybierz profil i kliknij „Wykryj dane osobowe”.
3. Przejrzyj listę wykryć. Każde wykrycie ma pole wyboru (domyślnie zaznaczone), typ danych,
   fragment, miejsce (strona, akapit, arkusz) i pewność. Odznacz te, których nie chcesz anonimizować.
   „Zaznacz wszystkie” i „Odznacz wszystkie” działają na wszystkie wykrycia albo tylko na typ
   wybrany w filtrze „Typ danych”. Pozycje „Powtórzenie w pliku” to inne wystąpienia już wykrytej
   wartości. Fragment, którego aplikacja nie wykryła, oznacz ręcznie (rozdział 5.1). Wybór zapisuje
   się w pliku roboczym: zostaje po przełączeniu na inny plik i po odświeżeniu okna. Eksport obejmuje
   tylko zaznaczone wykrycia i ręczne poprawki.
4. Kliknij „Eksportuj zanonimizowany plik”. Na stanowisku wybierz folder docelowy, na serwerze plik pobierze przeglądarka.

### Sposób anonimizacji: etykiety albo czarne zacienienie

Nad przypisem wybierz „Sposób anonimizacji” (ten sam wybór jest na ekranie **Wsadowo**). Aplikacja
zapamiętuje go w Twoich ustawieniach.

![Sposób anonimizacji na ekranie Dokumenty](img/eksport-sposob-anonimizacji.png)

- **Etykiety** (domyślnie) – dane są zastępowane zgodnie z profilem, np. etykietą typu `<PERSON>`,
  maską albo szyfrogramem.
- **Czarne zacienienie** – dane są zastępowane spacjami na czarnym tle, jak przy ręcznym
  zaczernieniu na papierze. Oryginalny tekst jest usuwany z pliku:
  - **DOCX** – spacje niełamiące z czarnym cieniowaniem i czarną czcionką (Word nie zwija ich
    i nie łamie na nich wiersza, a wyświetla je każda czcionka), także w nagłówkach, stopkach,
    przypisach i komentarzach; reszta formatowania zostaje,
  - **XLSX** – zakryte dane zastępują spacje niełamiące, a komórka dostaje czarne wypełnienie;
    gdy zakryto tylko fragment komórki, pozostały tekst ma białą czcionkę,
  - **PDF tekstowy** – czarne pola redakcji bez etykiety typu; tekst pod nimi jest trwale usuwany,
  - **PDF skan i obrazy** – zamalowanie na czarno (tak samo jak przy etykietach), warstwa OCR
    powstaje z obrazu już po zamalowaniu,
  - **TXT, CSV, XML** – spacje niełamiące (bez koloru, bo format go nie ma),
  - **paczki z Legislatora** – ten sam tryb dla dokumentów wynikowych.

  Długość zacienienia (liczbę spacji) ustawisz w **Ustawieniach** („Eksport: czarne zacienienie”):
  taka jak długość oryginału albo zawsze stała (np. 8), żeby nie zdradzać długości ukrytego tekstu. Typy z operatorem
  „Pozostaw” w profilu nie są zacieniane. Zacienienie nie używa szyfrowania, więc nie da się go
  odwrócić kluczem; to, co zakryto, aplikacja zapisuje w pliku roboczym (razem z kopią oryginału),
  dopóki plik roboczy nie zostanie usunięty. Przypis o wyłączeniu jawności działa tak samo w obu
  trybach. Dziennik audytu zapisuje, którego sposobu użyto.

### 5.1. Ręczna korekta wykryć

- **Dodanie**: zaznacz fragment myszą w podglądzie i kliknij prawym przyciskiem (z klawiatury:
  Shift+F10 albo klawisz menu). „Anonimizuj jako…” oznacza ten jeden fragment, „Anonimizuj wszystkie
  wystąpienia jako…” – każde wystąpienie tego tekstu w dokumencie (np. login, nazwa firmy). Typy
  szybkie: Osoba, PESEL, Adres, Numer dokumentu, Inne; pozostałe w „Więcej typów…”. Fragment
  dostaje oznaczenie „ręcznie”.
- **Poprawa wykrycia**: kliknij podświetlenie. Menu: „Usuń wykrycie”, „Zmień typ”, „Popraw zakres”
  (rozszerz do granic słów, o słowo w lewo/prawo, skróć o pierwsze/ostatnie słowo), „Zastosuj do
  wszystkich wystąpień”, „Usuń wszystkie takie same w dokumencie”.
- **Dodaj do profilu**: z tego samego menu fraza trafia do listy „zawsze anonimizuj” albo „zawsze
  ignoruj” bieżącego profilu (działa od następnej analizy). Profil wbudowany najpierw skopiuj.
- **Cofnij / Ponów**: przyciski nad podglądem albo Ctrl+Z i Ctrl+Y. Obejmują wszystkie ręczne zmiany,
  także zaznaczanie na liście wykryć i prostokąty.
- **PDF i obrazy**: pod podglądem tekstu jest podgląd stron. Przeciągnij myszą po stronie, żeby
  zaznaczyć prostokąt do zaczernienia (np. podpis, pieczątka, zdjęcie). Kliknij ramkę, żeby ją usunąć:
  czarna ramka to obszar zaznaczony ręcznie, kolorowa – wykrycie (usunięcie ramki usuwa wykrycie).
  Na PDF z warstwą tekstu prostokąt usuwa także tekst pod nim.

Ręczne zmiany są zapisywane w pliku roboczym (oryginał się nie zmienia) i uwzględniane w eksporcie,
kontroli przypisu i szyfrowaniu (klucz deanonimizacji). Dziennik zapisuje, kto, co i kiedy zmienił
oraz liczby wg typu danych, bez treści.

Jak wygląda wynik:

- **DOCX** – tekst zamieniany z zachowaniem formatowania, także w tabelach, nagłówkach, stopkach,
  przypisach i komentarzach. Śledzone zmiany są przyjmowane, autorzy usuwani.
- **XLSX** – wszystkie arkusze, komórki tekstowe i liczbowe (np. PESEL zapisany jako liczba), nazwy
  arkuszy. Formuły nie są zmieniane.
- **PDF tekstowy** – prawdziwa redakcja: tekst pod czarnym polem jest usuwany z pliku, reszta strony
  pozostaje zaznaczalna i przeszukiwalna.
- **PDF skan i obrazy** – rozpoznawanie tekstu (OCR, polski i angielski), zamalowanie danych na obrazie
  i nowa warstwa tekstu już bez danych osobowych, więc wynik nadal da się przeszukiwać. Warstwę
  tekstu dostaje każda strona skanu, także ta, na której nic nie zakrywasz. Przy eksporcie aplikacja
  sprawdza tekst takich stron ponownie: jeśli znajdzie dane, których nie było w przeglądzie, wstrzymuje
  eksport i dopisuje je do przeglądu (oznaczone „Kontrola OCR przy eksporcie”). Zdecyduj, czy je zakryć,
  i wyeksportuj plik ponownie.
- **Szyfrowanie (odwracalne) w PDF** – zaszyfrowana wartość jest dłuższa niż miejsce po zakrytym
  tekście, więc w samym PDF jej nie zmieścisz. Dlatego strony z zaszyfrowanymi danymi aplikacja
  szyfruje kluczem i zapisuje obok eksportu w pliku `…_szyfrogram.json` (jak przy obrazach, rozdział 5a).
  Przechowuj go razem z PDF; przywrócisz go na ekranie Deanonimizacja (rozdział 8). W DOCX, XLSX,
  TXT i CSV zaszyfrowana wartość jest wpisana w tekst i osobny plik nie jest potrzebny.
- **Paczka Legislatora** – wynikiem jest `<nazwa>_zanonimizowany.zip` z dokumentami do publikacji
  (`akt.docx` oraz PDF-y aktu, uzasadnienia i załączników). Pliki techniczne i podpis są pomijane.

## 5a. Obrazy

Ekran **Obrazy** służy do zakrywania danych osobowych na zdjęciach i skanach JPG, PNG, TIFF i BMP.
Obowiązują te same zasady co w dokumentach: oryginał tylko do odczytu, praca na pliku roboczym,
wynik zawsze w nowym pliku.

1. Kliknij „Otwórz obrazy” albo przeciągnij obrazy na ekran. Inne pliki (np. DOCX) są pomijane
   z komunikatem – otwórz je na ekranie Dokumenty.
2. Wybierz profil i kliknij „Wykryj dane osobowe”. Tekst odczytuje lokalny OCR (Tesseract, język
   polski i angielski), bez połączenia z internetem.
3. Po lewej jest **oryginał** z kolorowymi ramkami wykryć, po prawej **wynik (podgląd)** – dokładnie
   tak, jak będzie wyglądał eksport. Podgląd odświeża się po każdej zmianie.
4. Na liście wykryć widać typ danych i pewność. Odznacz wykrycie, którego nie chcesz zakrywać.
   Kliknij wiersz, aby podświetlić jego miejsce na oryginale (ponowne kliknięcie wyłącza
   podświetlenie).
5. Przeciągnij myszą po oryginale, żeby dodać prostokąt do zakrycia (np. podpis, pieczątka, twarz).
   Kliknij ramkę, żeby ją usunąć. Cofnij/Ponów (Ctrl+Z / Ctrl+Y) działa jak w dokumentach.
6. Kliknij „Eksportuj obraz z zakrytymi danymi”. Powstaje plik `<nazwa>_zanonimizowany.<rozszerzenie>`
   bez metadanych (EXIF). OCR nie rozpoznaje podpisów, twarzy ani pieczątek – zawsze obejrzyj podgląd.

**Odwracalne zakrycie.** Jeśli profil używa sposobu „Szyfrowanie (odwracalne)”, podaj klucz
(16, 24 albo 32 znaki) przed eksportem. Na obrazie te dane też są zamalowane, ale ich oryginalny
wygląd aplikacja szyfruje kluczem i zapisuje obok eksportu w pliku `…_szyfrogram.json`. Przechowuj
ten plik razem z obrazem; obraz przywrócisz na ekranie Deanonimizacja (rozdział 8, sekcja „Plik”). Dane z innymi
sposobami anonimizacji są zakrywane nieodwracalnie.

Obrazy otwarte na ekranie Obrazy są widoczne także w Dokumentach (to te same pliki robocze).
Analiza, ręczne zmiany i eksport trafiają do dziennika (bez treści).

## 6. Przypis o wyłączeniu jawności (art. 8 ust. 5 UDIP)

Przy eksporcie możesz zaznaczyć „Dodaj przypis o wyłączeniu jawności”. Przypis zawiera imię i nazwisko
osoby, która dokonała wyłączenia, oraz podstawę prawną:

- art. 5 ust. 2 UDIP – prywatność osoby fizycznej (domyślna),
- art. 5 ust. 2 UDIP – tajemnica przedsiębiorcy,
- art. 5 ust. 1 UDIP – tajemnica ustawowo chroniona (wpisz nazwę tajemnicy).

Możesz też wpisać przypis własny (np. dotyczący oświadczeń majątkowych) i zapisać go pod nazwą do
ponownego użycia. Aplikacja zapamiętuje Twoje ustawienia przypisu. Imię i nazwisko sprawdź przed każdym
eksportem.

Miejsce przypisu: DOCX – na końcu dokumentu, XLSX – osobny arkusz „Wyłączenie jawności”, PDF – na
ostatniej stronie, TXT – na końcu pliku, CSV i obrazy – osobny plik tekstowy obok.

## 7. Przetwarzanie wsadowe i dane tabelaryczne

**Przetwarzanie wsadowe**: wybierz wiele plików albo folder, profil i folder wyjściowy (nie może to być
folder źródłowy ani jego podfolder). Aplikacja anonimizuje wszystkie pliki bez przeglądu pojedynczych
wykryć i tworzy raport CSV z liczbą wykryć każdego rodzaju (bez wartości). Wyniki przejrzyj przed
publikacją; w razie wątpliwości otwórz plik na ekranie **Dokumenty**.

**Dane tabelaryczne** (CSV, XLSX): aplikacja rozpoznaje kolumny z danymi osobowymi po zawartości i po
nagłówkach („PESEL”, „Nazwisko”, „Telefon”…). Dla każdej kolumny wybierasz rodzaj danych i sposób
anonimizacji, a podgląd pokazuje pierwsze wiersze przed i po. Kolumny z danymi jawnymi („Znak sprawy”,
„Kwota”) nie są proponowane, ale możesz je dodać. Fragment komórki (np. login w kolumnie „Uwagi”)
zaznacz w podglądzie „przed” i kliknij prawym przyciskiem: zostanie zanonimizowany w każdej komórce
tabeli. Lista takich fragmentów jest pod podglądem; działa tam też Cofnij/Ponów.

## 8. Deanonimizacja

Ekran **Deanonimizacja** jest dostępny tylko dla osób uprawnionych. Działa wyłącznie dla danych
zanonimizowanych sposobem „Szyfrowanie (odwracalne)”: wklej tekst, podaj klucz użyty przy anonimizacji
(16, 24 albo 32 znaki) i kliknij „Odszyfruj”. Bez właściwego klucza danych nie da się odzyskać. Klucza
aplikacja nie zapisuje, więc przechowuj go bezpiecznie poza aplikacją.

**Plik.** W sekcji „Plik” odszyfrujesz cały wyeksportowany plik. Wybierz plik, podaj klucz i kliknij
„Odszyfruj plik”:

- **DOCX, XLSX, TXT, CSV** – wystarczy plik i klucz. Zaszyfrowane wartości zostaną zamienione na
  oryginalne, formatowanie DOCX zostaje bez zmian.
- **PDF i obrazy** – wybierz też plik `…_szyfrogram.json` zapisany obok eksportu (rozdziały 5 i 5a).
  PDF lub obraz musi być dokładnie tym plikiem, który powstał przy eksporcie (po edycji lub ponownym
  zapisie aplikacja go nie przyjmie). W PDF strony z zaszyfrowanymi danymi są podmieniane na wersję
  bez zakrycia tych danych i pozostają przeszukiwalne. Przypis o wyłączeniu jawności na takiej stronie
  znika razem z nią.

Dane zakryte innym sposobem niż szyfrowanie pozostają zakryte. Wynik zapisuje się jako nowy plik
`<nazwa>_odszyfrowany.<rozszerzenie>` w wybranym folderze (w przeglądarce: do pobrania); aplikacja go
nie przechowuje.

## 9. Dziennik i statystyki (administrator)

Każda operacja jest zapisywana w dzienniku: kto, kiedy, nazwa pliku, rodzaj operacji i liczby wykrytych
danych wg rodzaju. Dziennik nigdy nie zawiera treści dokumentów ani wykrytych wartości.

### Aktualizacje (administrator)

Przy starcie aplikacja sprawdza w tle, czy na GitHubie jest nowsza wersja (wysyła tylko zapytanie
o numer wersji, bez dokumentów i danych; bez internetu nic się nie dzieje). Jeśli jest, pojawia się
komunikat „Dostępna aktualizacja X.Y.Z” z listą zmian:

1. Kliknij „Pobierz i zainstaluj” (albo „Później”). Pasek pokazuje postęp pobierania; aplikacja
   sprawdza sumę kontrolną instalatora i przy niezgodności przerywa aktualizację.
2. Kliknij „Zainstaluj…”, przeczytaj instrukcję i kliknij „Zamknij aplikację i zainstaluj”.
3. Windows pokaże ostrzeżenie SmartScreen „System Windows ochronił ten komputer” (instalator nie ma
   jeszcze podpisu cyfrowego). Kliknij **„Więcej informacji”**, potem **„Uruchom mimo to”** i potwierdź
   prośbę o uprawnienia administratora.
4. Przejdź przez kreator. Ustawienia, profile, przypisy, dziennik i pliki robocze zostają bez zmian.

Ręczne sprawdzenie i wyłączenie: Ustawienia → Aktualizacje („Sprawdź aktualizacje”, przełącznik
„Sprawdzaj aktualizacje”). W trybie serwer komunikat widzą tylko administratorzy.

## 10. Najczęstsze pytania

- **Aplikacja nie znalazła nazwiska.** Dodaj je ręcznie w przeglądzie. Gdy powtarza się w wielu
  dokumentach, poproś administratora o dopisanie go do listy zabronionej w profilu.
- **Aplikacja anonimizuje nazwę urzędu albo ulicy.** Odznacz wykrycie albo dopisz wyraz do listy
  dozwolonej w profilu.
- **Skan ma słabą jakość.** OCR może pominąć dane. Sprawdź wynik szczególnie uważnie albo zamaluj
  fragmenty ręcznie.
- **„Silnik nieuruchomiony”.** Poczekaj na załadowanie modeli. Jeśli komunikat nie znika, zgłoś to
  administratorowi.
- **Aplikacja nie odpowiada przy starcie.** Kliknij „Spróbuj ponownie”, a jeśli to nie pomoże,
  zamknij okno i uruchom program jeszcze raz. Gdy problem się powtarza, wyślij administratorowi plik
  dziennika `%LOCALAPPDATA%\Anonimizator\logi\anonimizator.log` (wklej tę ścieżkę w pasek adresu
  Eksploratora plików). Dziennik nie zawiera treści dokumentów ani wykrytych danych.

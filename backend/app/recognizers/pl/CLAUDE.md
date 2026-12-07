## Polskie rozpoznawacze (backend/app/recognizers/pl/)
Presidio ma dla PL tylko PESEL. Dopisz `PatternRecognizer`y z walidacją sum kontrolnych i słowami kontekstowymi:
NIP, REGON (9 i 14), numer dowodu osobistego, paszport, KRS, NRB/IBAN PL, telefon PL, kod pocztowy, nr rejestracyjny pojazdu, prawo jazdy.
Każdy z testami: poprawne, błędna suma kontrolna, kontekst podnoszący wynik.

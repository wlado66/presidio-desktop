"""Walidacja sum kontrolnych polskich identyfikatorów."""

import re

_NON_ALNUM = re.compile(r"[^0-9A-Za-z]")


def clean(value: str) -> str:
    """Usuwa spacje, myślniki i inne separatory."""
    return _NON_ALNUM.sub("", value)


def _letter_value(ch: str) -> int:
    return ord(ch) - ord("A") + 10 if ch.isalpha() else int(ch)


def nip_valid(value: str) -> bool:
    digits = clean(value).upper().removeprefix("PL")
    if len(digits) != 10 or not digits.isdigit():
        return False
    weights = [6, 5, 7, 2, 3, 4, 5, 6, 7]
    check = sum(int(d) * w for d, w in zip(digits, weights, strict=False)) % 11
    return check != 10 and check == int(digits[9])


def regon_valid(value: str) -> bool:
    digits = clean(value)
    if not digits.isdigit():
        return False
    if len(digits) == 9:
        weights = [8, 9, 2, 3, 4, 5, 6, 7]
    elif len(digits) == 14:
        if not regon_valid(digits[:9]):
            return False
        weights = [2, 4, 8, 5, 0, 9, 7, 3, 6, 1, 2, 4, 8]
    else:
        return False
    check = sum(int(d) * w for d, w in zip(digits, weights, strict=False)) % 11 % 10
    return check == int(digits[-1])


def id_card_valid(value: str) -> bool:
    """Dowód osobisty: 3 litery + 6 cyfr, cyfra kontrolna na 4. pozycji."""
    code = clean(value).upper()
    if not re.fullmatch(r"[A-Z]{3}[0-9]{6}", code):
        return False
    weights = [7, 3, 1, 9, 7, 3, 1, 7, 3]
    return sum(_letter_value(c) * w for c, w in zip(code, weights, strict=True)) % 10 == 0


def passport_valid(value: str) -> bool:
    """Paszport: 2 litery + 7 cyfr, cyfra kontrolna na 3. pozycji."""
    code = clean(value).upper()
    if not re.fullmatch(r"[A-Z]{2}[0-9]{7}", code):
        return False
    weights = [7, 3, 9, 1, 7, 3, 1, 7, 3]
    return sum(_letter_value(c) * w for c, w in zip(code, weights, strict=True)) % 10 == 0


def nrb_valid(value: str) -> bool:
    """Numer rachunku bankowego (NRB, 26 cyfr), kontrola jak dla IBAN PL."""
    digits = clean(value).upper().removeprefix("PL")
    if len(digits) != 26 or not digits.isdigit():
        return False
    rearranged = digits[2:] + "2521" + digits[:2]  # P=25, L=21
    return int(rearranged) % 97 == 1


def pesel_valid(value: str) -> bool:
    """PESEL: 11 cyfr, ostatnia kontrolna (wagi 1-3-7-9)."""
    digits = clean(value)
    if len(digits) != 11 or not digits.isdigit():
        return False
    weights = [1, 3, 7, 9, 1, 3, 7, 9, 1, 3]
    check = (10 - sum(int(d) * w for d, w in zip(digits, weights, strict=False)) % 10) % 10
    return check == int(digits[10])


def luhn_valid(value: str) -> bool:
    """Algorytm Luhna (karty płatnicze, IMEI)."""
    digits = clean(value)
    if not digits.isdigit() or len(digits) < 2:
        return False
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
    return total % 10 == 0


def pwz_valid(value: str) -> bool:
    """Numer prawa wykonywania zawodu lekarza (NIL): 7 cyfr, pierwsza kontrolna.

    Cyfra kontrolna = suma(cyfra_i * i, i = 1..6, po cyfrach 2-7) mod 11; nigdy 0.
    """
    digits = clean(value)
    if len(digits) != 7 or not digits.isdigit():
        return False
    check = sum(int(d) * (i + 1) for i, d in enumerate(digits[1:])) % 11
    return check != 0 and check == int(digits[0])

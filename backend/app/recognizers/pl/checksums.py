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

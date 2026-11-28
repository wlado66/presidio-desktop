"""Skrót hasła konta awaryjnego dla instalatora: `python -m app.auth.hash_cli WEJŚCIE WYJŚCIE`.

Hasło jest czytane z pliku tymczasowego (instalator tworzy go w swoim katalogu
tymczasowym i usuwa zaraz po użyciu), a skrót argon2 zapisywany do pliku wyjściowego.
Hasło nie pojawia się w linii poleceń ani w zmiennych środowiskowych.
"""

import sys
from pathlib import Path

from app.auth.service import hash_password

MIN_LENGTH = 12


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("Użycie: python -m app.auth.hash_cli WEJŚCIE WYJŚCIE", file=sys.stderr)  # noqa: T201
        return 2
    source, target = Path(argv[0]), Path(argv[1])
    password = source.read_text(encoding="utf-8-sig").rstrip("\r\n")
    if len(password) < MIN_LENGTH:
        print(f"Hasło musi mieć co najmniej {MIN_LENGTH} znaków.", file=sys.stderr)  # noqa: T201
        return 1
    target.write_text(hash_password(password), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

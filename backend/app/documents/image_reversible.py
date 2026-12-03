"""Odwracalne zakrycie obszarów obrazu (operator „Szyfrowanie (odwracalne)”).

Eksport obrazu zawsze ma zamalowane miejsca z danymi. Dla typów danych z operatorem
„encrypt” oryginalne piksele tych miejsc są zapisywane w osobnym pliku obok eksportu
(`<nazwa>_szyfrogram.json`), zaszyfrowane kluczem użytkownika (AES-GCM, klucz jak
w Presidio: 16, 24 albo 32 znaki). Bez klucza plik jest bezużyteczny; klucza aplikacja
nie zapisuje.

Przywrócenie (ekran Deanonimizacja) wkleja odszyfrowane fragmenty i ponownie zamalowuje
miejsca zakryte nieodwracalnie (inne operatory), także gdy nachodzą na zaszyfrowane.
Szyfrogram jest związany z konkretnym plikiem eksportu (SHA-256 jako dane uwierzytelnione).
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import io
import json
import os
from dataclasses import dataclass, field

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from PIL import Image, ImageDraw

FORMAT = "anonimizator/obraz-szyfrogram"
VERSION = 1
SUFFIX = "_szyfrogram.json"
FILL = (0, 0, 0)

PixelBox = tuple[int, int, int, int]  # x0, y0, x1, y1 w pikselach (x1, y1 bez włączenia)


class ReversibleError(ValueError):
    """Niepoprawny plik szyfrogramu, inny obraz albo zły klucz."""


@dataclass
class FrameAreas:
    """Obszary jednej klatki: zaszyfrowane (do przywrócenia) i zakryte na stałe."""

    reversible: list[PixelBox] = field(default_factory=list)
    covered: list[PixelBox] = field(default_factory=list)


def sidecar_name(export_name: str) -> str:
    stem = export_name.rsplit(".", 1)[0] if "." in export_name else export_name
    return stem + SUFFIX


def _key(key: str) -> bytes:
    raw = key.encode("utf-8")
    if len(raw) not in (16, 24, 32):
        raise ReversibleError("Klucz musi mieć 16, 24 albo 32 znaki (AES-128, 192 albo 256 bitów).")
    return raw


def _png(image: Image.Image) -> str:
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _clamp(box: PixelBox, size: tuple[int, int]) -> PixelBox | None:
    w, h = size
    x0, y0, x1, y1 = max(0, box[0]), max(0, box[1]), min(w, box[2]), min(h, box[3])
    return (x0, y0, x1, y1) if x1 > x0 and y1 > y0 else None


def seal(
    originals: list[Image.Image],
    areas: dict[int, FrameAreas],
    key: str,
    image_bytes: bytes,
) -> bytes:
    """Plik szyfrogramu dla eksportu `image_bytes` (zawartość pliku obrazu wynikowego).

    originals: klatki oryginału (przed zamalowaniem), w kolejności klatek eksportu.
    """
    _key(key)
    frames = []
    for index, frame in enumerate(originals):
        a = areas.get(index)
        if a is None:
            continue
        patches = []
        for box in a.reversible:
            clamped = _clamp(box, frame.size)
            if clamped:
                patches.append({"box": list(clamped), "png": _png(frame.crop(clamped))})
        covered = [list(c) for b in a.covered if (c := _clamp(b, frame.size))]
        if patches:
            frames.append({"index": index, "patches": patches, "covered": covered})
    payload = json.dumps({"frames": frames}).encode("utf-8")
    return seal_payload(payload, key, image_bytes, FORMAT, "image_sha256")


def seal_payload(payload: bytes, key: str, file_bytes: bytes, fmt: str, hash_field: str) -> bytes:
    """Plik szyfrogramu: `payload` zaszyfrowany kluczem (AES-GCM), związany z plikiem
    eksportu `file_bytes` (jego SHA-256 jest danymi uwierzytelnionymi)."""
    aes = AESGCM(_key(key))
    digest = hashlib.sha256(file_bytes).hexdigest()
    nonce = os.urandom(12)
    data = aes.encrypt(nonce, payload, digest.encode("ascii"))
    doc = {
        "format": fmt,
        "version": VERSION,
        hash_field: digest,
        "nonce": base64.b64encode(nonce).decode("ascii"),
        "data": base64.b64encode(data).decode("ascii"),
    }
    return json.dumps(doc, indent=1).encode("utf-8")


def open_payload(
    sidecar: bytes, key: str, file_bytes: bytes, fmt: str, hash_field: str, what: str
) -> bytes:
    """Odszyfrowana zawartość pliku szyfrogramu. `what`: „obrazu”, „PDF” (do komunikatów)."""
    try:
        doc = json.loads(sidecar.decode("utf-8"))
        if doc.get("format") != fmt:
            raise ValueError
        if int(doc.get("version", 0)) > VERSION:
            raise ReversibleError("Plik szyfrogramu pochodzi z nowszej wersji aplikacji.")
        digest = str(doc[hash_field])
        nonce = base64.b64decode(doc["nonce"])
        data = base64.b64decode(doc["data"])
    except ReversibleError:
        raise
    except (ValueError, KeyError, TypeError, binascii.Error, UnicodeDecodeError) as exc:
        raise ReversibleError(f"To nie jest plik szyfrogramu {what} z Anonimizatora.") from exc
    if hashlib.sha256(file_bytes).hexdigest() != digest:
        raise ReversibleError(
            f"Plik szyfrogramu nie pasuje do tego pliku. Wybierz plik {what} wyeksportowany "
            "razem z tym szyfrogramem (bez późniejszych zmian)."
        )
    try:
        return AESGCM(_key(key)).decrypt(nonce, data, digest.encode("ascii"))
    except InvalidTag as exc:
        raise ReversibleError("Nieprawidłowy klucz: nie udało się odszyfrować danych.") from exc


def restore(frames: list[Image.Image], sidecar: bytes, key: str, image_bytes: bytes) -> int:
    """Przywraca zaszyfrowane obszary w klatkach `frames` (w miejscu).

    Zwraca liczbę przywróconych obszarów. Błąd: inny obraz, zły klucz, uszkodzony plik.
    """
    payload = open_payload(sidecar, key, image_bytes, FORMAT, "image_sha256", "obrazu")
    restored = 0
    for entry in json.loads(payload.decode("utf-8"))["frames"]:
        index = int(entry["index"])
        if not 0 <= index < len(frames):
            raise ReversibleError("Plik szyfrogramu nie pasuje do tego obrazu.")
        frame = frames[index]
        for patch in entry["patches"]:
            x0, y0, x1, y1 = (int(v) for v in patch["box"])
            with Image.open(io.BytesIO(base64.b64decode(patch["png"]))) as img:
                frame.paste(img.convert(frame.mode), (x0, y0))
            restored += 1
        draw = ImageDraw.Draw(frame)
        for x0, y0, x1, y1 in entry.get("covered", []):
            draw.rectangle((x0, y0, x1 - 1, y1 - 1), fill=FILL)
    return restored

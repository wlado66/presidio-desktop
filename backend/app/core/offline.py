"""Wymuszenie pracy offline: żadnych pobrań modeli ani telemetrii w czasie działania."""

import os

OFFLINE_ENV = {
    "HF_HUB_OFFLINE": "1",
    "TRANSFORMERS_OFFLINE": "1",
    "HF_DATASETS_OFFLINE": "1",
    "HF_HUB_DISABLE_TELEMETRY": "1",
    "DO_NOT_TRACK": "1",
}


def enforce_offline() -> None:
    """Blokuje dostęp bibliotek do internetu (zmienne środowiskowe i tldextract)."""
    for key, value in OFFLINE_ENV.items():
        os.environ[key] = value
    _offline_tldextract()


def _offline_tldextract() -> None:
    """EmailRecognizer w Presidio używa tldextract, który domyślnie pobiera listę domen
    (Public Suffix List) z internetu. Podmieniamy go na wersję z listą wbudowaną w pakiet."""
    import tldextract.tldextract as tld

    if not getattr(tld.TLD_EXTRACTOR, "_anonimizator_offline", False):
        extractor = tld.TLDExtract(suffix_list_urls=(), cache_dir=None)
        extractor._anonimizator_offline = True  # type: ignore[attr-defined]
        tld.TLD_EXTRACTOR = extractor

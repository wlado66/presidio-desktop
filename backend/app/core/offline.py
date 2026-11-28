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
    """Ustawia zmienne środowiskowe blokujące dostęp bibliotek do internetu."""
    for key, value in OFFLINE_ENV.items():
        os.environ[key] = value

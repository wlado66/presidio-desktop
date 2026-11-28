# Anonimizator

Przyjazna aplikacja dla Windows 11 do wykrywania i anonimizacji danych osobowych,
zbudowana na bibliotekach [Presidio](https://github.com/data-privacy-stack/presidio).
Działa w pełni offline, na pojedynczym stanowisku lub jako serwer dla ok. 10 użytkowników.

Plan, decyzje i zasady pracy: [CLAUDE.md](CLAUDE.md).

## Stan: Etap 1 (szkielet)

- Backend FastAPI (`backend/app`): `/api/health`, `/api/engine/status`, `/api/engine/start`,
  dokumentacja API pod `/api/docs`. Silnik Presidio ładuje się w tle po starcie.
- Frontend React + Fluent UI v9 (`frontend/`): nawigacja po wszystkich ekranach z planu,
  interfejs po polsku z przełączeniem na angielski, motyw jasny/ciemny wg systemu.
- Tryb stanowiskowy (`desktop/launcher.py`): backend na 127.0.0.1 + okno WebView2.

## Uruchomienie (deweloperskie)

Wymagania: Python 3.12, [uv](https://docs.astral.sh/uv/), Node.js 22.

```powershell
uv sync --extra desktop
# modele językowe (jednorazowo, w instalatorze będą dołączone):
uv run python -m spacy download pl_core_news_lg; uv run python -m spacy download en_core_web_lg

cd frontend; npm ci; npm run build; cd ..

uv run anonimizator          # okno aplikacji (tryb stanowiskowy)
uv run anonimizator-server   # sam serwer: http://127.0.0.1:8765
```

Podczas pracy nad interfejsem: `uv run anonimizator-server` oraz `npm run dev` w `frontend/`
(Vite przekierowuje `/api` do backendu).

## Testy i lint

```powershell
uv run ruff check .; uv run ruff format --check .; uv run mypy; uv run pytest
cd frontend; npm run lint; npm test
```

## Ustawienia (zmienne środowiskowe)

| Zmienna | Domyślnie | Opis |
|---|---|---|
| `ANONIMIZATOR_MODE` | `station` | `station` albo `server` |
| `ANONIMIZATOR_HOST` / `ANONIMIZATOR_PORT` | `127.0.0.1` / `8765` | adres serwera |
| `ANONIMIZATOR_LANGUAGES` | `["pl","en"]` | języki analizowanych danych |
| `ANONIMIZATOR_NLP_CONFIG_FILE` | – | własny YAML silnika NLP Presidio |
| `ANONIMIZATOR_PRELOAD_ENGINE` | `true` | ładowanie silnika przy starcie |

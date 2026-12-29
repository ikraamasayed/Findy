# Findy

Findy is an early-stage lost-and-found pet board for helping people reunite
missing pets with their owners. The project is being built as a small,
beginner-friendly Python application.

## Current status

This branch contains the initial FastAPI service and reusable prototype
helpers:

- `GET /health` reports whether the service is running.
- `app.normalise` maps common Hindi and Marathi animal and colour words to
  searchable English terms.
- `app.poster` renders shareable WhatsApp and A4 missing-pet posters as PNGs.

The normaliser and poster generator are Python helpers, not public API routes
yet. Database-backed case and sighting flows are planned, but are not
implemented in this stage.

## Requirements

- Python 3.11
- PostgreSQL for the planned database-backed features; the current health
  endpoint does not require a database.

## Run locally

From this directory in PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/health` to check the service. It should return:

```json
{"status":"ok"}
```

The `.env` file contains local settings and must not be committed. The example
uses a placeholder PostgreSQL URL; replace it with a local database URL before
using database-backed features.

## Run tests

```powershell
python -m pytest -q
```

The tests cover the health endpoint, text normalisation, and poster image
generation.

## Project notes

See [DECISIONS.md](DECISIONS.md) for the architecture choices, privacy goals,
and features intentionally deferred from this stage.

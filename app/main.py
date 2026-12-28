"""FastAPI application entry point.

Run locally:  uvicorn app.main:app --reload
"""

from fastapi import FastAPI

app = FastAPI(title="Pet Board", version="0.1.0")


@app.get("/health")
def health() -> dict:
    """Liveness check: returns OK without touching the database."""
    return {"status": "ok"}

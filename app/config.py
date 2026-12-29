"""Settings read from environment variables (and a local .env file).

Beginners: `os.environ.get(name, default)` reads a variable and falls back
to the default when it is not set. Nothing secret is hard-coded here.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_DIR / ".env")

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql+psycopg://USER:PASSWORD@localhost:5432/petboard",
)
UPLOAD_DIR = PROJECT_DIR / os.environ.get("UPLOAD_DIR", "uploads")
BASE_URL = os.environ.get("BASE_URL", "http://localhost:8000")

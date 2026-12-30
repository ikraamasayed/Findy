"""Settings read from environment variables (and a local .env file).

Beginners: `os.environ.get(name, default)` reads a variable and falls back
to the default when it is not set. Nothing secret is hard-coded here.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_DIR / ".env")

# In production this is a PostgreSQL URL (see .env.example). Locally, and in
# the tests, it falls back to a file next to the code so `uvicorn` starts with
# no setup at all. The models use only types that work on both.
DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    f"sqlite:///{PROJECT_DIR / 'petboard.db'}",
)
UPLOAD_DIR = PROJECT_DIR / os.environ.get("UPLOAD_DIR", "uploads")
BASE_URL = os.environ.get("BASE_URL", "http://localhost:8000").rstrip("/")

# Photos are stored in the database as JPEG bytes, so this is the only limit
# that matters: the long edge after shrinking, and the size we accept before it.
PHOTO_MAX_SIDE = int(os.environ.get("PHOTO_MAX_SIDE", "900"))
PHOTO_MAX_BYTES = int(os.environ.get("PHOTO_MAX_BYTES", str(8 * 1024 * 1024)))

# How long a case stays in the "similar photos" shortlist. Older cases are
# almost never the same animal, and they slow every search down.
MATCH_DAYS = int(os.environ.get("MATCH_DAYS", "45"))

# A case is deleted on its own after this many days. See DECISIONS.md: a missing
# pet either turns up within weeks or the trail goes cold, and a public post
# with a photo that nobody maintains is a privacy problem, not an archive.
EXPIRY_DAYS = int(os.environ.get("EXPIRY_DAYS", "120"))
EXPIRY_WARNING_DAYS = int(os.environ.get("EXPIRY_WARNING_DAYS", "14"))

# The admin page lists reported conversations. Empty means the page does not
# exist at all, which is the right default for a public deployment.
ADMIN_KEY = os.environ.get("ADMIN_KEY", "")

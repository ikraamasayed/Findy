"""One rule for time: store UTC, show relative times, accept IST from the form.

Mumbai is UTC+5:30 all year, with no daylight saving, so a fixed zone is safe.
Storing UTC and converting at the edges is the habit that survives a move to
another city; storing "whatever the laptop said" is the one that bites.
"""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def now() -> datetime:
    """The current time in UTC, without a timezone attached.

    Columns are plain DATETIME, so every value we store is this shape. That
    keeps SQLite (local and tests) and PostgreSQL (production) identical.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)


def from_ist(text: str) -> datetime | None:
    """Read a datetime-local form value (IST) and return it as naive UTC."""
    text = (text or "").strip()
    if not text:
        return None
    try:
        local = datetime.fromisoformat(text)
    except ValueError:
        return None
    if local.tzinfo is None:
        local = local.replace(tzinfo=IST)
    return local.astimezone(timezone.utc).replace(tzinfo=None)


def to_ist(moment: datetime) -> datetime:
    """For display, when an absolute time is wanted rather than '3 hours ago'."""
    return moment.replace(tzinfo=timezone.utc).astimezone(IST)

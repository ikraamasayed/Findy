"""The two tables: a lost-pet case and a sighting of one.

Two tables only, on purpose (see DECISIONS.md). Contact happens through the
private `contact_token` link, so there is no message table.

Privacy rule that the whole app depends on: `lat` and `lon` are stored so the
poster and the map can be added later, but no public page ever renders them.
The same goes for `contact_token` and the reporter's phone number. There is a
test for each of those.
"""

from datetime import datetime  # noqa: F401  (used in annotations)

from sqlalchemy import Column, DateTime, LargeBinary
from sqlmodel import Field, SQLModel

from app.clock import now


class Case(SQLModel, table=True):
    """One missing pet. `code` is what a person reads out loud: BAN-004."""

    id: int | None = Field(default=None, primary_key=True)
    code: str = Field(index=True, unique=True)
    name: str
    species: str            # cat / dog / rabbit / parrot / other
    colour: str             # white / black / brown / orange / grey / golden / mixed
    pattern: str = "unknown"  # solid / tabby / calico / tuxedo / points / unknown
    area: str               # one name from app/areas.py
    description: str = ""
    description_normalised: str = Field(default="", index=True)
    status: str = Field(default="missing", index=True)  # missing / reunited
    lat: float | None = None
    lon: float | None = None
    contact_token: str = Field(index=True, unique=True)
    reporter_name: str = ""
    reporter_phone: str = ""
    photo: bytes | None = Field(
        default=None, sa_column=Column(LargeBinary, nullable=True)
    )
    photo_signature: str = ""   # see app/photos.py
    watchers: int = 0           # people who tapped "keep an eye out"; a count, no identities
    created_at: datetime = Field(
        default_factory=now, sa_column=Column(DateTime, nullable=False)
    )
    last_seen_at: datetime = Field(
        default_factory=now, sa_column=Column(DateTime, nullable=False)
    )


class Sighting(SQLModel, table=True):
    """Someone says they saw this pet. No account needed."""

    id: int | None = Field(default=None, primary_key=True)
    case_id: int = Field(foreign_key="case.id", index=True)
    area: str
    seen_at: datetime = Field(
        default_factory=now, sa_column=Column(DateTime, nullable=False)
    )
    note: str = ""
    reporter_name: str = ""
    reporter_phone: str = ""
    photo: bytes | None = Field(
        default=None, sa_column=Column(LargeBinary, nullable=True)
    )
    created_at: datetime = Field(
        default_factory=now, sa_column=Column(DateTime, nullable=False)
    )


class CodeCounter(SQLModel, table=True):
    """The highest case number ever issued in one area.

    It exists so a code is never handed out twice: see `board.next_code`. A row
    per area, one integer, and it only ever goes up.
    """

    area: str = Field(primary_key=True)
    last_number: int = 0

"""The chat between the owner of a case and the person who found the animal.

Two rules decide the whole design:

1. A chat belongs to a case. There is no inbox you can message someone from,
   and no way to start a conversation out of the blue. The finder starts it by
   sending a sighting on the case; the owner answers from their private page.

2. Both sides stay pseudonymous until a person chooses otherwise. Neither phone
   number is rendered in a chat message. The owner's private page already shows
   the finder's number, because the finder typed it there for that purpose; the
   chat itself never repeats it.
"""

from datetime import datetime

from sqlalchemy import Column, DateTime
from sqlmodel import Field, SQLModel

from app.clock import now


class ChatThread(SQLModel, table=True):
    """One conversation about one case, between one finder and the owner."""

    id: int | None = Field(default=None, primary_key=True)
    case_id: int = Field(foreign_key="case.id", index=True)
    token: str = Field(index=True, unique=True)   # the finder's way back in
    finder_name: str = ""
    finder_phone: str = ""
    reported: bool = Field(default=False, index=True)
    report_note: str = ""
    created_at: datetime = Field(
        default_factory=now, sa_column=Column(DateTime, nullable=False)
    )


class ChatMessage(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    thread_id: int = Field(foreign_key="chatthread.id", index=True)
    from_owner: bool = False
    body: str
    reported: bool = Field(default=False, index=True)
    report_note: str = ""
    created_at: datetime = Field(
        default_factory=now, sa_column=Column(DateTime, nullable=False)
    )

"""Attributes a machine proposed for a case, and the owner's answer to them.

Nothing here is trusted until `confirmed` is true. A proposal is stored with the
value the extractor read, how confident it was, and which extractor it came
from. The owner confirms, corrects or clears it on the private page, and only
then does it appear on the public page or in search.
"""

from datetime import datetime

from sqlalchemy import Column, DateTime
from sqlmodel import Field, SQLModel

from app.clock import now


class CaseAttribute(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    case_id: int = Field(foreign_key="case.id", index=True)
    name: str = Field(index=True)          # e.g. "eyes", from app/attributes.py
    value: str = Field(index=True)         # e.g. "blue"
    confidence: float = 0.0                # what the extractor thought
    source: str = "local"                  # "local" (Pillow) or "model" (a VLM)
    confirmed: bool = Field(default=False, index=True)
    created_at: datetime = Field(
        default_factory=now, sa_column=Column(DateTime, nullable=False)
    )

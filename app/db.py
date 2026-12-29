"""The database connection, in one place.

`get_session` is a FastAPI dependency: every request that touches the database
asks for one, and it is closed when the request ends.
"""

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlmodel import Session, SQLModel

from app.config import DATABASE_URL

# SQLite refuses connections shared between threads unless this is set. It is
# ignored on PostgreSQL, so the same code runs in both places.
_connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=_connect_args, pool_pre_ping=True)


def get_session() -> Iterator[Session]:
    with Session(engine) as session:
        yield session


def create_db_and_tables() -> None:
    """Create the tables from the models.

    The deployed app runs `alembic upgrade head` instead, so schema changes are
    versioned. The tests use this, and `tests/test_migrations.py` proves the two
    agree.
    """
    SQLModel.metadata.create_all(engine)

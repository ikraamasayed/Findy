"""The migration and the models must describe the same tables.

The app ships an Alembic migration and the tests build tables from the models.
If those two drift apart, a deploy breaks in a way no other test would catch,
so this compares them directly.
"""

import tempfile
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect
from sqlmodel import SQLModel

from app.config import PROJECT_DIR
import app.models  # noqa: F401  - importing registers the tables on SQLModel.metadata


def _migrated_columns() -> dict[str, list[str]]:
    path = Path(tempfile.mkdtemp()) / "migrated.db"
    config = Config(str(PROJECT_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(PROJECT_DIR / "alembic"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{path}")
    command.upgrade(config, "head")
    inspector = inspect(create_engine(f"sqlite:///{path}"))
    return {
        table: sorted(column["name"] for column in inspector.get_columns(table))
        for table in inspector.get_table_names()
        if table != "alembic_version"
    }


def _model_columns() -> dict[str, list[str]]:
    return {
        table.name: sorted(column.name for column in table.columns)
        for table in SQLModel.metadata.sorted_tables
    }


def test_migration_matches_the_models():
    assert _migrated_columns() == _model_columns()

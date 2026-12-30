"""a count of people keeping an eye out for a case

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-30

The feed's action row has a heart. It is a plain counter with no identities
attached: the board never learns who tapped it, and the browser remembers its
own tap in a cookie.
"""

from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "case",
        sa.Column("watchers", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("case", "watchers")

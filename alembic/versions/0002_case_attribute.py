"""attributes read off a photo, and the owner's confirmation

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-30

One row per attribute per case. `confirmed` is the only thing that decides
whether the public page and the search can see it.
"""

from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "caseattribute",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("case_id", sa.Integer(), sa.ForeignKey("case.id"), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("value", sa.String(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("source", sa.String(), nullable=False),
        sa.Column("confirmed", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_caseattribute_case_id", "caseattribute", ["case_id"])
    op.create_index("ix_caseattribute_name", "caseattribute", ["name"])
    op.create_index("ix_caseattribute_value", "caseattribute", ["value"])
    op.create_index("ix_caseattribute_confirmed", "caseattribute", ["confirmed"])


def downgrade() -> None:
    op.drop_table("caseattribute")

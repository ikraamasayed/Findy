"""the per-case chat between the owner and the finder

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-30

Two tables: a thread per finder per case, and its messages. Access is by
token, so no user table is needed.
"""

from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chatthread",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("case_id", sa.Integer(), sa.ForeignKey("case.id"), nullable=False),
        sa.Column("token", sa.String(), nullable=False),
        sa.Column("finder_name", sa.String(), nullable=False),
        sa.Column("finder_phone", sa.String(), nullable=False),
        sa.Column("reported", sa.Boolean(), nullable=False),
        sa.Column("report_note", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_chatthread_case_id", "chatthread", ["case_id"])
    op.create_index("ix_chatthread_token", "chatthread", ["token"], unique=True)
    op.create_index("ix_chatthread_reported", "chatthread", ["reported"])

    op.create_table(
        "chatmessage",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("thread_id", sa.Integer(), sa.ForeignKey("chatthread.id"), nullable=False),
        sa.Column("from_owner", sa.Boolean(), nullable=False),
        sa.Column("body", sa.String(), nullable=False),
        sa.Column("reported", sa.Boolean(), nullable=False),
        sa.Column("report_note", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_chatmessage_thread_id", "chatmessage", ["thread_id"])
    op.create_index("ix_chatmessage_reported", "chatmessage", ["reported"])


def downgrade() -> None:
    op.drop_table("chatmessage")
    op.drop_table("chatthread")

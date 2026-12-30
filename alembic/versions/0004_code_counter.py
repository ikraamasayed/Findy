"""a per-area counter so a case code is never handed out twice

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-30

Codes used to be "the next free number in this area", which meant deleting
BAN-002 and posting another Bandra case produced a new BAN-002. A code is
printed on a poster, sent over WhatsApp and encoded in a QR, so a reused code
sends someone looking for one pet to the photo of another. This table holds the
highest number ever issued per area, and only ever goes up.
"""

from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "codecounter",
        sa.Column("area", sa.String(), primary_key=True),
        sa.Column("last_number", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_table("codecounter")

"""Ustawienia rozpoznawaczy: własne rozpoznawacze i wyłączone wbudowane.

Revision ID: 0005
Revises: 0004
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "custom_recognizers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(80), nullable=False, unique=True),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "disabled_recognizers",
        sa.Column("name", sa.String(120), primary_key=True),
    )


def downgrade() -> None:
    op.drop_table("disabled_recognizers")
    op.drop_table("custom_recognizers")

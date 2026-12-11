"""Add updated_at to payments and charges

Revision ID: d4e5f6a7b8c9
Revises: c9d0e1f2a3b4
Create Date: 2026-12-11 00:00:00.000000

Add nullable updated_at column to payments and charges tables.
Backfill existing rows with created_at value.
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "d4e5f6a7b8c9"
down_revision = "c9d0e1f2a3b4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Add updated_at column to payments
    op.add_column(
        "payments",
        sa.Column("updated_at", sa.DateTime(), nullable=True),
    )

    # Add updated_at column to charges
    op.add_column(
        "charges",
        sa.Column("updated_at", sa.DateTime(), nullable=True),
    )

    # Backfill payments: set updated_at = created_at where updated_at is NULL
    op.execute(
        "UPDATE payments SET updated_at = created_at WHERE updated_at IS NULL"
    )

    # Backfill charges: set updated_at = created_at where updated_at is NULL
    op.execute(
        "UPDATE charges SET updated_at = created_at WHERE updated_at IS NULL"
    )


def downgrade() -> None:
    op.drop_column("payments", "updated_at")
    op.drop_column("charges", "updated_at")

"""add unit status and freeze (Item 9)

Revision ID: b4e8c1d2a9f3
Revises: f7989751065b
Create Date: 2026-12-29

Adds units.status (available | blocked | under_repair, default available)
and units.is_frozen (default false). Existing units get the defaults, so
nothing changes until a landlord sets them.
"""
from alembic import op
import sqlalchemy as sa


revision = "b4e8c1d2a9f3"
down_revision = "f7989751065b"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "units",
        sa.Column("status", sa.String(), nullable=False, server_default="available"),
    )
    op.add_column(
        "units",
        sa.Column("is_frozen", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )


def downgrade():
    op.drop_column("units", "is_frozen")
    op.drop_column("units", "status")

"""add unit status note (block reason)

Revision ID: c7d2e9a4b1f6
Revises: b4e8c1d2a9f3
Create Date: 2026-12-30

Adds units.status_note: an optional short reason shown when a unit is
Blocked or Under repair (e.g. "Construction until March").
"""
from alembic import op
import sqlalchemy as sa


revision = "c7d2e9a4b1f6"
down_revision = "b4e8c1d2a9f3"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("units", sa.Column("status_note", sa.String(), nullable=True))


def downgrade():
    op.drop_column("units", "status_note")

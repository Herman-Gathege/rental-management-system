"""add organization notification email + landlord email alerts switch

Revision ID: d3a8f1c5e7b2
Revises: c7d2e9a4b1f6
Create Date: 2026-12-30
"""
from alembic import op
import sqlalchemy as sa


revision = "d3a8f1c5e7b2"
down_revision = "c7d2e9a4b1f6"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("organizations", sa.Column("notification_email", sa.String(length=254), nullable=True))
    # Existing organizations start with landlord email alerts ON.
    op.add_column(
        "organizations",
        sa.Column("landlord_email_alerts", sa.Boolean(), nullable=False, server_default=sa.true()),
    )


def downgrade():
    op.drop_column("organizations", "landlord_email_alerts")
    op.drop_column("organizations", "notification_email")

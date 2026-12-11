"""Add lease transfer link (Bundle 2 — transfer tenant between units)

Adds leases.transferred_from_lease_id: when a tenant is transferred from one
unit to another, the new lease points back at the lease it replaced. The two
leases form one tenancy "chain"; billing_service settles rent and deposit
across the whole chain so the tenant keeps one balance and one deposit.

Nullable, no backfill: every existing lease is the start of its own chain.

Revision ID: 7f3c2a9e1b04
Revises: d4e5f6a7b8c9
Create Date: 2026-12-11
"""
from alembic import op
import sqlalchemy as sa


revision = "7f3c2a9e1b04"
down_revision = "d4e5f6a7b8c9"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "leases",
        sa.Column("transferred_from_lease_id", sa.String(), nullable=True),
    )
    op.create_index(
        "ix_leases_transferred_from_lease_id",
        "leases",
        ["transferred_from_lease_id"],
    )
    op.create_foreign_key(
        "fk_leases_transferred_from_lease_id",
        "leases",
        "leases",
        ["transferred_from_lease_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade():
    op.drop_constraint(
        "fk_leases_transferred_from_lease_id", "leases", type_="foreignkey"
    )
    op.drop_index("ix_leases_transferred_from_lease_id", table_name="leases")
    op.drop_column("leases", "transferred_from_lease_id")

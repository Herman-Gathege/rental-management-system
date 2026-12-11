"""Bundle 3: optional water, garbage, electricity and service-charge deposits

- properties: one on/off switch per optional deposit (all off by default)
- leases: the four optional amounts, plus the water rate and basis
- charges: deposit_kind labels each deposit charge (base / water / garbage /
  electricity / service_charge). Existing deposit charges are marked "base".

Revision ID: 8a4d1c6e2f57
Revises: 7f3c2a9e1b04
"""
from alembic import op
import sqlalchemy as sa

revision = "8a4d1c6e2f57"
down_revision = "7f3c2a9e1b04"
branch_labels = None
depends_on = None


PROPERTY_FLAGS = (
    "offers_water_deposit",
    "offers_garbage_deposit",
    "offers_electricity_deposit",
    "offers_service_charge_deposit",
)

LEASE_AMOUNTS = (
    "water_deposit",
    "water_deposit_rate",
    "water_deposit_basis",
    "garbage_deposit",
    "electricity_deposit",
    "service_charge_deposit",
)


def upgrade():
    for col in PROPERTY_FLAGS:
        op.add_column(
            "properties",
            sa.Column(col, sa.Boolean(), nullable=False, server_default=sa.false()),
        )

    for col in LEASE_AMOUNTS:
        op.add_column("leases", sa.Column(col, sa.Numeric(12, 2), nullable=True))

    op.add_column("charges", sa.Column("deposit_kind", sa.String(), nullable=True))
    op.execute("UPDATE charges SET deposit_kind = 'base' WHERE charge_type = 'deposit'")


def downgrade():
    op.drop_column("charges", "deposit_kind")
    for col in reversed(LEASE_AMOUNTS):
        op.drop_column("leases", col)
    for col in reversed(PROPERTY_FLAGS):
        op.drop_column("properties", col)

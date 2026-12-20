"""add utility billing fields to leases

Revision ID: 5c58892b813f
Revises: 8a4d1c6e2f57
Create Date: 2026-12-21 01:08:20.741166

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '5c58892b813f'
down_revision: Union[str, Sequence[str], None] = '8a4d1c6e2f57'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('leases', sa.Column('water_per_unit_rate', sa.Numeric(12, 2), nullable=True))
    op.add_column('leases', sa.Column('water_previous_reading', sa.Numeric(12, 2), nullable=True))
    op.add_column('leases', sa.Column('water_current_reading', sa.Numeric(12, 2), nullable=True))
    op.add_column('leases', sa.Column('water_last_read_at', sa.Date(), nullable=True))
    op.add_column('leases', sa.Column('garbage_monthly', sa.Numeric(12, 2), nullable=True))
    op.add_column('leases', sa.Column('electricity_monthly', sa.Numeric(12, 2), nullable=True))
    op.add_column('leases', sa.Column('service_charge_monthly', sa.Numeric(12, 2), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('leases', 'service_charge_monthly')
    op.drop_column('leases', 'electricity_monthly')
    op.drop_column('leases', 'garbage_monthly')
    op.drop_column('leases', 'water_last_read_at')
    op.drop_column('leases', 'water_current_reading')
    op.drop_column('leases', 'water_previous_reading')
    op.drop_column('leases', 'water_per_unit_rate')

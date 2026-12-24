"""add email_verified to users

Revision ID: f7989751065b
Revises: 5c58892b813f
Create Date: 2026-12-24 16:38:55.748607

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f7989751065b'
down_revision: Union[str, Sequence[str], None] = '5c58892b813f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'users',
        sa.Column('email_verified', sa.Boolean(), nullable=True, server_default='false'),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('users', 'email_verified')

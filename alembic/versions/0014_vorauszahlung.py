"""Vorauszahlung beim Einchecken: auf der Rechnung separat abgezogen

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-01 10:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0014'
down_revision: Union[str, None] = '0013'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('rechnung', sa.Column('vorauszahlung', sa.Numeric(10, 2), nullable=False, server_default='0'))


def downgrade() -> None:
    op.drop_column('rechnung', 'vorauszahlung')

"""sync: keywords.description, drop accounts.has_error / proxy_url

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-26

0001 пересоздавалась после того, как её уже накатили на локальные БД.
Эта миграция доводит такую БД до текущих моделей и ничего не делает
на БД, созданной актуальной 0001 (поэтому IF EXISTS / IF NOT EXISTS).
"""
from typing import Sequence, Union

from alembic import op


revision: str = '0002'
down_revision: Union[str, None] = '0001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute('ALTER TABLE keywords ADD COLUMN IF NOT EXISTS description VARCHAR(255)')
    op.execute('ALTER TABLE accounts DROP COLUMN IF EXISTS has_error')
    op.execute('ALTER TABLE accounts DROP COLUMN IF EXISTS proxy_url')


def downgrade() -> None:
    # description остаётся: актуальная 0001 создаёт её сама
    op.execute("ALTER TABLE accounts ADD COLUMN IF NOT EXISTS has_error BOOLEAN DEFAULT false")
    op.execute('ALTER TABLE accounts ADD COLUMN IF NOT EXISTS proxy_url VARCHAR')

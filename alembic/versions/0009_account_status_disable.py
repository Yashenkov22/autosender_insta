"""accounts.status: 'disable' у выключенных аккаунтов

Статус теперь меняется вместе с is_active. Аккаунты, выключенные раньше,
остались со старым статусом — приводим их к 'disable'. Схема не меняется.

Revision ID: 0009
Revises: 0008
"""
from alembic import op


revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE accounts SET status = 'disable' WHERE is_active IS NOT TRUE")


def downgrade() -> None:
    # прежний статус не хранится
    op.execute("UPDATE accounts SET status = 'ok' WHERE status = 'disable'")

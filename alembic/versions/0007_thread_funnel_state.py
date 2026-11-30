"""threads: funnel_state, funnel_state_at

Состояние треда в воронке директа (ThreadFunnelStateEnum, строкой).
Существующие треды получают 'skipped': иначе, когда воронка директа заработает,
бот поздоровается во всех старых переписках. Новые треды — 'new'.

Revision ID: 0007
Revises: 0006
"""
from alembic import op
import sqlalchemy as sa


revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # сначала с default 'skipped' — им заполнятся все существующие строки
    op.add_column('threads',
                  sa.Column('funnel_state', sa.String(length=32),
                            nullable=False, server_default='skipped'))
    op.alter_column('threads', 'funnel_state', server_default='new')
    op.add_column('threads',
                  sa.Column('funnel_state_at', sa.TIMESTAMP(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('threads', 'funnel_state_at')
    op.drop_column('threads', 'funnel_state')

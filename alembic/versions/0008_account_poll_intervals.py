"""accounts: threads_poll_interval, comments_poll_interval, threads_polled_at, comments_polled_at

Периодичность фоновых опросов аккаунта (чаты и комментарии) и время последней постановки задачи.

Revision ID: 0008
Revises: 0007
"""
from alembic import op
import sqlalchemy as sa


revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('accounts',
                  sa.Column('threads_poll_interval', sa.Interval(), nullable=False,
                            server_default=sa.text("interval '10 minutes'")))
    op.add_column('accounts',
                  sa.Column('comments_poll_interval', sa.Interval(), nullable=False,
                            server_default=sa.text("interval '15 minutes'")))
    op.add_column('accounts',
                  sa.Column('threads_polled_at', sa.TIMESTAMP(timezone=True), nullable=True))
    op.add_column('accounts',
                  sa.Column('comments_polled_at', sa.TIMESTAMP(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('accounts', 'comments_polled_at')
    op.drop_column('accounts', 'threads_polled_at')
    op.drop_column('accounts', 'comments_poll_interval')
    op.drop_column('accounts', 'threads_poll_interval')

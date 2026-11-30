"""funnels: greeting_replies, greeting_yes_replies, greeting_no_replies

«Воронка директа»: варианты приветствия с вопросом и ответов на «да» / «нет».
Формат как у comment_replies: {"variants": [{"id", "text", "sent"}], "recent": [id]}.

Revision ID: 0006
Revises: 0005
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


COLUMNS = ('greeting_replies', 'greeting_yes_replies', 'greeting_no_replies')


def upgrade() -> None:
    for col in COLUMNS:
        op.add_column('funnels',
                      sa.Column(col,
                                postgresql.JSONB(astext_type=sa.Text()),
                                nullable=False,
                                server_default=sa.text('\'{"variants": [], "recent": []}\'::jsonb')))


def downgrade() -> None:
    for col in reversed(COLUMNS):
        op.drop_column('funnels', col)

"""reply variants: strings -> {id, text, sent}

funnels.comment_replies / dm_replies:
    было  {"variants": ["текст", ...], "recent": ["текст", ...]}
    стало {"variants": [{"id": "a1b2c3d4", "text": "текст", "sent": 0}, ...], "recent": ["a1b2c3d4", ...]}

recent при переводе очищается (раньше там были тексты, а не id).

Revision ID: 0005
Revises: 0004
"""
from alembic import op


revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


COLUMNS = ('comment_replies', 'dm_replies')


def upgrade() -> None:
    for col in COLUMNS:
        op.execute(f"""
            UPDATE funnels SET {col} = jsonb_build_object(
                'variants', COALESCE((
                    SELECT jsonb_agg(
                        CASE WHEN jsonb_typeof(v) = 'string'
                             THEN jsonb_build_object('id', substr(md5(random()::text || ord::text), 1, 8),
                                                     'text', v #>> '{{}}',
                                                     'sent', 0)
                             ELSE v END
                        ORDER BY ord)
                    FROM jsonb_array_elements(COALESCE({col} -> 'variants', '[]'::jsonb)) WITH ORDINALITY AS t(v, ord)
                ), '[]'::jsonb),
                'recent', '[]'::jsonb
            )
        """)


def downgrade() -> None:
    for col in COLUMNS:
        op.execute(f"""
            UPDATE funnels SET {col} = jsonb_build_object(
                'variants', COALESCE((
                    SELECT jsonb_agg(
                        CASE WHEN jsonb_typeof(v) = 'object' THEN v -> 'text' ELSE v END
                        ORDER BY ord)
                    FROM jsonb_array_elements(COALESCE({col} -> 'variants', '[]'::jsonb)) WITH ORDINALITY AS t(v, ord)
                ), '[]'::jsonb),
                'recent', '[]'::jsonb
            )
        """)

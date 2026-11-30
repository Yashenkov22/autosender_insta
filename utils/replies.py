"""
Варианты ответов воронки (funnels.comment_replies / funnels.dm_replies).

Формат JSONB:
    {
        'variants': [{'id': 'a1b2c3d4', 'text': 'Sent it to your DMs 💌', 'sent': 12}, ...],
        'recent':   ['a1b2c3d4', ...]      # id последних отправленных, свежие первыми
    }

Список, а не словарь {текст: счётчик}: jsonb хранит ключи объекта отсортированными
(по длине, затем по байтам), так что порядок вариантов (A, B, C) терялся бы,
а правка текста меняла бы сам ключ.
"""

import copy
import random
import re
import secrets

from typing import Literal, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.base import Funnel


ReplyKind = Literal['comment', 'dm', 'greeting', 'greeting_yes', 'greeting_no']

KIND_TO_COLUMN = {'comment': 'comment_replies',
                  'dm': 'dm_replies',
                  # «Воронка директа»: приветствие с вопросом и ответы на «да» / «нет»
                  'greeting': 'greeting_replies',
                  'greeting_yes': 'greeting_yes_replies',
                  'greeting_no': 'greeting_no_replies'}

VARIANTS_MAX = 20
RECENT_LIMIT = 3                      # не повторять последние N (если вариантов больше N)
DM_TEXT_MAX_LEN = 1000                # лимит Instagram на сообщение в директ
TEXT_MAX_LEN = {'comment': 2200,      # лимит Instagram на комментарий
                'dm': DM_TEXT_MAX_LEN,
                'greeting': DM_TEXT_MAX_LEN,
                'greeting_yes': DM_TEXT_MAX_LEN,
                'greeting_no': DM_TEXT_MAX_LEN}

PLACEHOLDERS = ('username', 'link')
PLACEHOLDER_RE = re.compile(r'\{(\w+)\}')


def new_variant_id() -> str:
    return secrets.token_hex(4)


def normalize_replies(raw: Optional[dict]) -> dict:
    """Приводит JSONB к актуальному формату (старые варианты-строки тоже понимает)."""
    raw = raw or {}
    variants = []
    for v in raw.get('variants') or []:
        if isinstance(v, str):
            v = {'id': new_variant_id(), 'text': v, 'sent': 0}
        variants.append({'id': str(v['id']), 'text': v['text'], 'sent': int(v.get('sent') or 0)})
    ids = {v['id'] for v in variants}
    recent = [r for r in raw.get('recent') or [] if r in ids]
    return {'variants': variants, 'recent': recent}


def unknown_placeholders(text: str) -> list[str]:
    return sorted({p for p in PLACEHOLDER_RE.findall(text) if p not in PLACEHOLDERS})


def render_reply(text: str, username: str, link: Optional[str]) -> str:
    values = {'username': username or '', 'link': link or ''}
    return PLACEHOLDER_RE.sub(lambda m: values.get(m.group(1), m.group(0)), text).strip()


def pick_variant(replies: dict, has_link: bool = True) -> Optional[dict]:
    """
    Случайный вариант, кроме последних отправленных (пока есть из чего выбрать).
    Ссылки нет — варианты с {link} пропускаются (если остались другие).
    """
    variants = replies['variants']
    if not has_link:
        variants = [v for v in variants if '{link}' not in v['text']] or variants
    if not variants:
        return None
    blocked = set(replies['recent'][:min(RECENT_LIMIT, len(variants) - 1)])
    pool = [v for v in variants if v['id'] not in blocked] or variants
    return random.choice(pool)


async def lock_funnel(funnel_id: int, session: AsyncSession) -> Optional[Funnel]:
    """Воронка под FOR UPDATE: правки админа и счётчики воркеров не перетирают друг друга."""
    return await session.scalar(
        select(Funnel)
        .where(Funnel.id == funnel_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def get_replies(funnel: Funnel, kind: ReplyKind) -> dict:
    return normalize_replies(copy.deepcopy(getattr(funnel, KIND_TO_COLUMN[kind])))


def set_replies(funnel: Funnel, kind: ReplyKind, replies: dict):
    # новый объект, иначе SQLAlchemy не заметит изменения JSONB
    setattr(funnel, KIND_TO_COLUMN[kind], copy.deepcopy(replies))


async def mark_variant_sent(funnel_id: int,
                            kind: ReplyKind,
                            variant_id: str,
                            session: AsyncSession):
    """+1 к счётчику варианта и запись в recent. Без commit — его делает вызывающий."""
    funnel = await lock_funnel(funnel_id, session)
    if funnel is None:
        return
    replies = get_replies(funnel, kind)
    for v in replies['variants']:
        if v['id'] == variant_id:
            v['sent'] += 1
            break
    else:
        return                        # вариант успели удалить — считать нечего
    replies['recent'] = ([variant_id] + [r for r in replies['recent'] if r != variant_id])[:RECENT_LIMIT]
    set_replies(funnel, kind, replies)

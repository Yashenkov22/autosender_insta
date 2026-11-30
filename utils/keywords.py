"""Поиск ключей воронки в тексте (комментарии, сообщения в директ)."""

import re
import unicodedata

from typing import Callable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.base import Account, Funnel, Keyword
from utils.enums import KeywordMatchEnum


WORD_RE = re.compile(r'\w+')


def normalize(s: str) -> str:
    s = unicodedata.normalize('NFKC', s).casefold()
    return s.replace('ё', 'е')


async def get_active_funnel_keywords(session: AsyncSession,
                                     account_id: int) -> list[Keyword]:
    """Активные ключи активной воронки неархивного аккаунта. Порядок стабильный — по id."""
    stmt = (
        select(Keyword)
        .join(Funnel, Keyword.funnel_id == Funnel.id)
        .join(Account, Funnel.account_id == Account.id)
        .where(
            Funnel.account_id == account_id,
            Account.archived_at.is_(None),
            Funnel.is_active.is_(True),
            Keyword.is_active.is_(True),
        )
        .order_by(Keyword.id)
    )
    return list((await session.scalars(stmt)).all())


async def is_funnel_running(session: AsyncSession, account_id: int) -> bool:
    """Воронка аккаунта включена и аккаунт не в архиве."""
    stmt = (
        select(Funnel.id)
        .join(Account, Funnel.account_id == Account.id)
        .where(Funnel.account_id == account_id,
               Funnel.is_active.is_(True),
               Account.archived_at.is_(None))
    )
    return (await session.scalar(stmt)) is not None


def _within_one_edit(a: str, b: str) -> bool:
    """Расстояние Левенштейна между a и b не больше 1."""
    if a == b:
        return True
    la, lb = len(a), len(b)
    if abs(la - lb) > 1:
        return False
    if la > lb:
        a, b, la, lb = b, a, lb, la
    i = j = 0
    edited = False
    while i < la and j < lb:
        if a[i] == b[j]:
            i += 1
            j += 1
            continue
        if edited:
            return False
        edited = True
        if la == lb:   # замена
            i += 1
        j += 1         # вставка в b / замена
    return True


def build_matcher(keywords: list[Keyword]) -> Callable[[str | None], Keyword | None]:
    """
    Собирает матчер из ключей воронки.

    Возвращает функцию text -> Keyword | None: сам ключ, по которому сработало.

    EXACT    — весь текст целиком равен триггеру;
    CONTAINS — триггер встречается в тексте как отдельное слово/фраза
               (эмодзи, пунктуация и # вокруг не мешают);
    FUZZY    — как CONTAINS + опечатка в одну букву для однословных
               триггеров от 4 символов (kness, knes → knees).

    Сначала проверяются все EXACT, потом остальные по id ключа.
    При дубле триггера в разных ключах выигрывает ключ с меньшим id.
    """
    exact: dict[str, Keyword] = {}
    patterns: list[tuple[re.Pattern, list[str], Keyword]] = []

    for keyword in keywords:
        triggers = sorted(
            {normalize(t).strip() for t in (keyword.triggers or []) if t and t.strip()},
            key=len,
            reverse=True,
        )
        if not triggers:
            continue

        if keyword.match_mode == KeywordMatchEnum.EXACT:
            for trigger in triggers:
                exact.setdefault(trigger, keyword)
            continue

        pattern = re.compile(
            r'(?<!\w)(?:' + '|'.join(map(re.escape, triggers)) + r')(?!\w)'
        )
        fuzzy = []
        if keyword.match_mode == KeywordMatchEnum.FUZZY:
            fuzzy = [t for t in triggers if len(t) >= 4 and WORD_RE.fullmatch(t)]
        patterns.append((pattern, fuzzy, keyword))

    def match(text: str | None) -> Keyword | None:
        if not text:
            return None
        normalized = normalize(text)

        keyword = exact.get(normalized.strip())
        if keyword is not None:
            return keyword

        words = None
        for pattern, fuzzy, keyword in patterns:
            if pattern.search(normalized):
                return keyword
            if fuzzy:
                if words is None:
                    words = WORD_RE.findall(normalized)
                if any(_within_one_edit(w, t) for t in fuzzy for w in words if len(w) >= 4):
                    return keyword
        return None

    return match

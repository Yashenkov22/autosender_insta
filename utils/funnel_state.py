"""
Состояние треда в воронке директа (threads.funnel_state).

Меняется только условным UPDATE: «перевести в X, если сейчас Y». Так два воркера,
одновременно увидевшие новое сообщение, не отправят два приветствия:
отправляет тот, у кого переход прошёл (функция вернула True).

Пример:
    if await set_thread_funnel_state(thread.id, ThreadFunnelStateEnum.GREETING_SENT,
                                     session, only_from=[ThreadFunnelStateEnum.NEW]):
        await session.commit()
        ...отправить приветствие...
"""

from datetime import datetime, timezone
from typing import Iterable, Optional

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from db.base import Thread
from utils.enums import ThreadFunnelStateEnum


def _values(states: Optional[Iterable[ThreadFunnelStateEnum]]) -> list[str]:
    return [ThreadFunnelStateEnum(s).value for s in states or []]


async def set_thread_funnel_state(thread_id: int,
                                  state: ThreadFunnelStateEnum,
                                  session: AsyncSession,
                                  only_from: Optional[Iterable[ThreadFunnelStateEnum]] = None,
                                  not_from: Optional[Iterable[ThreadFunnelStateEnum]] = None) -> bool:
    """
    Атомарно переводит тред в state и ставит funnel_state_at = сейчас.
    only_from — переход только из этих состояний; not_from — из любых, кроме этих.
    Возвращает True, если строка обновилась. Без commit — его делает вызывающий.
    """
    query = (
        update(Thread)
        .where(Thread.id == thread_id)
        .values(funnel_state=ThreadFunnelStateEnum(state).value,
                funnel_state_at=datetime.now(tz=timezone.utc))
        .returning(Thread.id)
        .execution_options(synchronize_session='fetch')
    )
    if only_from is not None:
        query = query.where(Thread.funnel_state.in_(_values(only_from)))
    if not_from:
        query = query.where(Thread.funnel_state.not_in(_values(not_from)))

    result = await session.execute(query)
    return result.scalar_one_or_none() is not None

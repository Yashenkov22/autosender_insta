"""Вкладка «Обзор» админки: карточки KPI, таблица групп/аккаунтов, меню групп."""

from datetime import date, datetime, time, timedelta
from typing import Literal, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, HTTPException, Query, status

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from auth.scopes import ScopeEnum
from auth.utils import CurrentAdmin

from db.base import Account, AccountGroup, Event
from db.queries import execute_and_catch_db_error

from utils.dependencies import admin_dependency, session_dependency
from utils.enums import EventTypeEnum
from utils.schemas import (OverviewAccountRowSchema,
                           OverviewGroupMenuItemSchema,
                           OverviewGroupMenuSchema,
                           OverviewGroupRowSchema,
                           OverviewMetricsSchema,
                           OverviewPeriodSchema,
                           OverviewSchema)

from config import ID_LIST_FOR_PERMISSION


overview_router = APIRouter(tags=['Overview'],
                            prefix='/overview')


NO_GROUP = 'none'
NO_GROUP_NAME = 'Без группы'
NO_GROUP_COLOR = '#464654'

PERIOD_DAYS = {'today': 1, '7d': 7, '30d': 30}

# метрика -> типы событий, которые она считает
METRIC_EVENT_TYPES = {
    'keys_comment': (EventTypeEnum.KEYWORD_COMMENT,),
    'keys_dm': (EventTypeEnum.KEYWORD_DM,),
    'no_keyword': (EventTypeEnum.DM_NO_KEYWORD,),
    'comment_replies_sent': (EventTypeEnum.COMMENT_REPLY_SENT,),
    'replies_sent': (EventTypeEnum.DM_SENT,),
    'user_replied': (EventTypeEnum.USER_REPLIED,),
    'not_delivered': (EventTypeEnum.NOT_DELIVERED,),
    'links_sent': (EventTypeEnum.LINK_SENT,),
}


# ---------------------------------------------------------------- helpers

def check_read_access(admin: CurrentAdmin):
    if not admin.has_scope(ScopeEnum.ACCOUNTS_READ.value):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail='Dont have permissions')


def resolve_period(period: str,
                   date_from: Optional[date],
                   date_to: Optional[date],
                   tz: str) -> OverviewPeriodSchema:
    """
    Периоды в календарных днях часового пояса админа.
    today / 7d / 30d заканчиваются концом сегодняшнего дня;
    custom — [date_from, date_to] включительно. Прошлый период — такой же длины перед текущим.
    """
    try:
        zone = ZoneInfo(tz)
    except (ZoneInfoNotFoundError, ValueError):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail=f'Unknown timezone: {tz}')

    if period == 'custom':
        if not date_from or not date_to:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                                detail='date_from and date_to are required for custom period')
        if date_from > date_to:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                                detail='date_from must be <= date_to')
        first_day, last_day = date_from, date_to
    else:
        last_day = datetime.now(zone).date()
        first_day = last_day - timedelta(days=PERIOD_DAYS[period] - 1)

    cur_from = datetime.combine(first_day, time.min, tzinfo=zone)
    cur_to = datetime.combine(last_day + timedelta(days=1), time.min, tzinfo=zone)
    length = cur_to - cur_from

    return OverviewPeriodSchema(date_from=cur_from,
                                date_to=cur_to,
                                prev_from=cur_from - length,
                                prev_to=cur_from,
                                tz=tz)


async def get_visible_accounts(admin: CurrentAdmin,
                               session: AsyncSession,
                               include_archived: bool) -> list[Account]:
    query = select(Account).order_by(Account.id)

    if not include_archived:
        query = query.where(Account.archived_at.is_(None))

    if not admin.is_superadmin:
        query = query.where(Account.id.in_(ID_LIST_FOR_PERMISSION or []))

    result = await execute_and_catch_db_error(session.execute(query),
                                              session)
    accounts = result.scalars().all()

    return [a for a in accounts if admin.can_see_account(a.id)]


async def get_groups(session: AsyncSession) -> list[AccountGroup]:
    result = await execute_and_catch_db_error(
        session.execute(select(AccountGroup).order_by(AccountGroup.id)),
        session,
    )
    return list(result.scalars().all())


async def count_events(account_ids: list[int],
                       period: OverviewPeriodSchema,
                       session: AsyncSession) -> dict[int, tuple[OverviewMetricsSchema, OverviewMetricsSchema]]:
    """{account_id: (метрики текущего периода, метрики прошлого)} одним запросом."""
    if not account_ids:
        return {}

    in_current = Event.created_at >= period.date_from
    in_previous = Event.created_at < period.prev_to

    columns = []
    for name, types in METRIC_EVENT_TYPES.items():
        is_type = Event.type.in_([t.value for t in types])
        columns.append(func.count(Event.id).filter(is_type, in_current).label(f'cur_{name}'))
        columns.append(func.count(Event.id).filter(is_type, in_previous).label(f'prev_{name}'))

    query = (
        select(Event.account_id, *columns)
        .where(
            and_(
                Event.account_id.in_(account_ids),
                Event.created_at >= period.prev_from,
                Event.created_at < period.date_to,
            )
        )
        .group_by(Event.account_id)
    )

    result = await execute_and_catch_db_error(session.execute(query),
                                              session)

    stats = {}
    for row in result.mappings():
        cur = OverviewMetricsSchema(**{n: row[f'cur_{n}'] for n in METRIC_EVENT_TYPES})
        prev = OverviewMetricsSchema(**{n: row[f'prev_{n}'] for n in METRIC_EVENT_TYPES})
        stats[row['account_id']] = (cur, prev)

    return stats


def sum_metrics(items: list[OverviewMetricsSchema]) -> OverviewMetricsSchema:
    return OverviewMetricsSchema(**{
        name: sum(getattr(m, name) for m in items)
        for name in METRIC_EVENT_TYPES
    })


def account_row(account: Account,
                stats: dict) -> OverviewAccountRowSchema:
    cur, prev = stats.get(account.id, (OverviewMetricsSchema(), OverviewMetricsSchema()))
    return OverviewAccountRowSchema(id=account.id,
                                    username=account.view_name or account.username,
                                    photo_url=account.photo_url,
                                    status=account.status,
                                    group_id=account.group_id,
                                    archived_at=account.archived_at,
                                    current=cur,
                                    previous=prev)


def parse_group_id(group_id: Optional[str]) -> int | str | None:
    """None — все группы, 'none' — без группы, число — конкретная группа."""
    if group_id is None or group_id == 'all':
        return None
    if group_id == NO_GROUP:
        return NO_GROUP
    if not group_id.isdigit():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="group_id must be an integer, 'all' or 'none'")
    return int(group_id)


# ---------------------------------------------------------------- endpoints

@overview_router.get('/groups',
                     response_model=OverviewGroupMenuSchema)
async def get_overview_group_menu(admin: admin_dependency,
                                  session: session_dependency,
                                  include_archived: bool = False):
    """Меню «ГРУППА ▾»: группы с числом аккаунтов (учитывает переключатель «+ архив»)."""
    check_read_access(admin)

    accounts = await get_visible_accounts(admin, session, include_archived)
    groups = await get_groups(session)

    counts: dict[int | None, int] = {}
    for a in accounts:
        counts[a.group_id] = counts.get(a.group_id, 0) + 1

    items = [
        OverviewGroupMenuItemSchema(id=g.id,
                                    name=g.name,
                                    color=g.color,
                                    accounts_count=counts.get(g.id, 0))
        for g in groups
    ]
    if counts.get(None):
        items.append(OverviewGroupMenuItemSchema(id=None,
                                                 name=NO_GROUP_NAME,
                                                 color=NO_GROUP_COLOR,
                                                 accounts_count=counts[None]))

    return OverviewGroupMenuSchema(total=len(accounts),
                                   groups=items)


@overview_router.get('',
                     response_model=OverviewSchema)
async def get_overview(admin: admin_dependency,
                       session: session_dependency,
                       group_id: Optional[str] = Query(None, description="ID группы, 'all' (по умолчанию) или 'none' — без группы"),
                       period: Literal['today', '7d', '30d', 'custom'] = '7d',
                       date_from: Optional[date] = None,
                       date_to: Optional[date] = None,
                       tz: str = 'UTC',
                       include_archived: bool = False):
    """
    Экран «Обзор».
    Все группы: totals по всем аккаунтам + строки групп с аккаунтами внутри.
    Одна группа: totals по группе + её аккаунты.
    """
    check_read_access(admin)

    selected = parse_group_id(group_id)
    period_data = resolve_period(period, date_from, date_to, tz)

    accounts = await get_visible_accounts(admin, session, include_archived)

    if selected == NO_GROUP:
        accounts = [a for a in accounts if a.group_id is None]
    elif selected is not None:
        group = await session.get(AccountGroup, selected)
        if not group:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                                detail='Group not found')
        accounts = [a for a in accounts if a.group_id == selected]

    stats = await count_events([a.id for a in accounts], period_data, session)
    rows = [account_row(a, stats) for a in accounts]

    totals = {
        'current': sum_metrics([r.current for r in rows]),
        'previous': sum_metrics([r.previous for r in rows]),
    }

    if selected is not None:
        return OverviewSchema(period=period_data,
                              totals=totals,
                              accounts=rows)

    by_group: dict[int | None, list[OverviewAccountRowSchema]] = {}
    for r in rows:
        by_group.setdefault(r.group_id, []).append(r)

    def group_row(gid, name, color):
        members = by_group.get(gid, [])
        return OverviewGroupRowSchema(id=gid,
                                      name=name,
                                      color=color,
                                      accounts_count=len(members),
                                      accounts=members,
                                      current=sum_metrics([m.current for m in members]),
                                      previous=sum_metrics([m.previous for m in members]))

    groups = [
        group_row(g.id, g.name, g.color)
        for g in await get_groups(session)
    ]
    if by_group.get(None):
        groups.append(group_row(None, NO_GROUP_NAME, NO_GROUP_COLOR))

    return OverviewSchema(period=period_data,
                          totals=totals,
                          groups=groups)

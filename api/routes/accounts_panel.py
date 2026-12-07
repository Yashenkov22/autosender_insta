"""Вкладка «Аккаунты» админки: список, статистика аккаунта, архив, тумблер бота."""

from datetime import date, datetime, timedelta, timezone
from typing import Literal, Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, status

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from auth.scopes import ScopeEnum
from auth.utils import CurrentAdmin

from db.base import Account, AccountGroup, Event, Funnel, Keyword
from db.queries import execute_and_catch_db_error

from utils.dependencies import admin_dependency, session_dependency
from utils.base import VisionUnavailableError, get_folder_profiles
from utils.enums import AccountStatusEnum, EventTypeEnum
from utils.schemas import (AccountCardSchema,
                           AccountListItemSchema,
                           AccountStatsDaySchema,
                           AccountStatsKeySchema,
                           AccountStatsSchema,
                           OverviewMetricsSchema,
                           OverviewStatsSchema,
                           PatchAccountArchiveSchema,
                           PatchAccountBotSchema,
                           PatchAccountCardSchema,
                           PollIntervalSchema,
                           POLL_UNITS)

from api.routes.overview import (METRIC_EVENT_TYPES,
                                 check_read_access,
                                 get_visible_accounts,
                                 resolve_period)


accounts_panel_router = APIRouter(tags=['Accounts panel'],
                                  prefix='/accounts')


TYPE_TO_METRIC = {
    t.value: name
    for name, types in METRIC_EVENT_TYPES.items()
    for t in types
}
KEY_EVENT_TYPES = (EventTypeEnum.KEYWORD_COMMENT.value,
                   EventTypeEnum.KEYWORD_DM.value)


# ---------------------------------------------------------------- helpers

def check_write_access(admin: CurrentAdmin):
    if not admin.has_scope(ScopeEnum.ACCOUNTS_WRITE.value):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail='Dont have permissions')


async def get_account_or_404(account_id: int,
                             admin: CurrentAdmin,
                             session: AsyncSession) -> Account:
    """Аккаунт с воронкой и ключами; 404, если его нет или админу он не виден."""
    visible_ids = {a.id for a in await get_visible_accounts(admin, session, include_archived=True)}
    if account_id not in visible_ids:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail='Account not found')

    account = await execute_and_catch_db_error(
        session.scalar(
            select(Account)
            .where(Account.id == account_id)
            .options(selectinload(Account.funnel).selectinload(Funnel.keywords))
        ),
        session,
    )
    if account is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail='Account not found')
    return account


async def count_keys_7d(account_ids: list[int],
                        tz: str,
                        session: AsyncSession) -> dict[int, int]:
    if not account_ids:
        return {}
    period = resolve_period('7d', None, None, tz)
    result = await execute_and_catch_db_error(
        session.execute(
            select(Event.account_id, func.count(Event.id))
            .where(
                Event.account_id.in_(account_ids),
                Event.type.in_(KEY_EVENT_TYPES),
                Event.created_at >= period.date_from,
                Event.created_at < period.date_to,
            )
            .group_by(Event.account_id)
        ),
        session,
    )
    return dict(result.all())


async def get_bot_states(account_ids: list[int],
                         session: AsyncSession) -> dict[int, bool]:
    if not account_ids:
        return {}
    result = await execute_and_catch_db_error(
        session.execute(
            select(Funnel.account_id, Funnel.is_active)
            .where(Funnel.account_id.in_(account_ids))
        ),
        session,
    )
    return dict(result.all())


def list_item(account: Account,
              keys_7d: dict[int, int],
              bot_states: dict[int, bool]) -> AccountListItemSchema:
    archived = account.archived_at is not None
    return AccountListItemSchema(id=account.id,
                                 username=account.username,
                                 view_name=account.view_name,
                                 photo_url=account.photo_url,
                                 group_id=account.group_id,
                                 status=account.status,
                                 archived_at=account.archived_at,
                                 is_active=bool(account.is_active),
                                 # нет воронки — боту нечем отвечать
                                 bot_active=bot_states.get(account.id, False),
                                 keys_7d=0 if archived else keys_7d.get(account.id, 0))


async def account_item(account: Account,
                       tz: str,
                       session: AsyncSession) -> AccountListItemSchema:
    return list_item(account,
                     await count_keys_7d([account.id], tz, session),
                     await get_bot_states([account.id], session))


def set_account_active(account: Account, active: bool):
    """
    is_active и status меняются вместе: выключен — disable, включён — ok.
    Включение намеренно затирает прежние warning / error (так договорились с фронтом).
    """
    account.is_active = active
    account.status = (AccountStatusEnum.OK if active else AccountStatusEnum.DISABLE).value


def field_error(code: int, field: str | None, message: str) -> HTTPException:
    """detail — текст для человека; field — какое поле формы подсветить (X-Error-Field)."""
    return HTTPException(status_code=code,
                         detail=message,
                         headers={'X-Error-Field': field} if field else None)


async def check_group_exists(group_id: int, session: AsyncSession):
    group = await execute_and_catch_db_error(session.get(AccountGroup, group_id), session)
    if not group:
        raise field_error(status.HTTP_404_NOT_FOUND, 'group_id',
                          'Группа не найдена — возможно, её удалили. Обновите список групп')


async def check_vision_profile(folder_id: str,
                               profile_id: str,
                               session: AsyncSession,
                               exclude_account_id: int | None = None):
    """
    Профиль свободен (не привязан к другому аккаунту) и есть в папке Vision.
    409 — занят, 400 — нет в папке, 502 — Vision недоступен.
    """
    query = select(Account.username).where(Account.folder_id == folder_id,
                                           Account.profile_id == profile_id)
    if exclude_account_id is not None:
        query = query.where(Account.id != exclude_account_id)
    taken_by = await execute_and_catch_db_error(session.scalar(query), session)
    if taken_by:
        raise field_error(status.HTTP_409_CONFLICT, 'profile_id',
                          f'Профиль уже занят аккаунтом @{taken_by}. Обновите список профилей')

    try:
        profiles = await get_folder_profiles(folder_id)
    except VisionUnavailableError as ex:
        print(ex)
        raise field_error(status.HTTP_502_BAD_GATEWAY, None,
                          'Vision недоступен, попробуйте ещё раз')
    if profile_id not in {p.get('id') for p in profiles}:
        raise field_error(status.HTTP_400_BAD_REQUEST, 'profile_id',
                          'Профиль не найден в этой папке Vision. Обновите список профилей')


def profile_conflict_from(ex: IntegrityError) -> bool:
    constraint = getattr(getattr(ex.orig, '__cause__', None), 'constraint_name', '') or str(ex.orig)
    return 'folder_profile' in constraint


async def account_card(account: Account, tz: str, session: AsyncSession) -> AccountCardSchema:
    item = await account_item(account, tz, session)
    return AccountCardSchema(**item.model_dump(),
                             created_at=account.created_at,
                             folder_id=account.folder_id,
                             profile_id=account.profile_id,
                             threads_poll=PollIntervalSchema.from_timedelta(account.threads_poll_interval),
                             comments_poll=PollIntervalSchema.from_timedelta(account.comments_poll_interval),
                             threads_polled_at=account.threads_polled_at,
                             comments_polled_at=account.comments_polled_at)


def checked_poll_interval(value: PollIntervalSchema | None, field: str):
    """Периодичность из PATCH -> timedelta; 400 с текстом, если она некорректна."""
    if value is None:
        raise field_error(status.HTTP_400_BAD_REQUEST, field, 'Укажите периодичность')
    if value.unit not in POLL_UNITS:
        raise field_error(status.HTTP_400_BAD_REQUEST, field,
                          'Единица периодичности: minutes, hours или days')
    if value.every < 1:
        raise field_error(status.HTTP_400_BAD_REQUEST, field,
                          'Периодичность должна быть больше нуля')
    return value.to_timedelta()


def add_metric(metrics: OverviewMetricsSchema, event_type: str, count: int):
    name = TYPE_TO_METRIC.get(event_type)
    if name:
        setattr(metrics, name, getattr(metrics, name) + count)


# ---------------------------------------------------------------- endpoints

@accounts_panel_router.get('',
                           response_model=list[AccountListItemSchema])
async def get_accounts_list(admin: admin_dependency,
                            session: session_dependency,
                            tz: str = 'UTC'):
    """Все видимые админу аккаунты, архивные включительно, по username."""
    check_read_access(admin)
    resolve_period('7d', None, None, tz)   # проверка tz до запросов

    accounts = await get_visible_accounts(admin, session, include_archived=True)
    accounts.sort(key=lambda a: a.username.casefold())
    ids = [a.id for a in accounts]

    keys_7d = await count_keys_7d([a.id for a in accounts if a.archived_at is None], tz, session)
    bot_states = await get_bot_states(ids, session)

    return [list_item(a, keys_7d, bot_states) for a in accounts]


@accounts_panel_router.get('/{account_id}/stats',
                           response_model=AccountStatsSchema)
async def get_account_stats(account_id: int,
                            admin: admin_dependency,
                            session: session_dependency,
                            period: Literal['today', '7d', '30d', 'custom'] = '7d',
                            date_from: Optional[date] = None,
                            date_to: Optional[date] = None,
                            tz: str = 'UTC'):
    """
    Подвкладка «Статистика»: плитки (totals), разбивка по ключам, таблица по дням.
    Всё за один период; прошлый период — такой же длины перед текущим.
    """
    check_read_access(admin)
    period_data = resolve_period(period, date_from, date_to, tz)
    account = await get_account_or_404(account_id, admin, session)

    zone = ZoneInfo(tz)
    first_day = period_data.date_from.date()
    last_day = (period_data.date_to - timedelta(days=1)).date()

    # одна выборка: (сутки в tz, ключ, тип) -> число, с запасом на прошлый период
    # и на сутки перед первым днём (для стрелки у самого старого дня)
    since = min(period_data.prev_from, period_data.date_from - timedelta(days=1))
    local_day = func.date(func.timezone(tz, Event.created_at))
    result = await execute_and_catch_db_error(
        session.execute(
            select(local_day, Event.keyword_id, Event.type, func.count(Event.id))
            .where(
                Event.account_id == account.id,
                Event.created_at >= since,
                Event.created_at < period_data.date_to,
            )
            .group_by(local_day, Event.keyword_id, Event.type)
        ),
        session,
    )
    rows = result.all()

    prev_first_day = period_data.prev_from.astimezone(zone).date()

    totals = OverviewStatsSchema(current=OverviewMetricsSchema(),
                                 previous=OverviewMetricsSchema())
    by_day: dict[date, OverviewMetricsSchema] = {}
    by_key: dict[int | None, OverviewStatsSchema] = {}

    for day, keyword_id, event_type, count in rows:
        in_current = first_day <= day <= last_day
        in_previous = prev_first_day <= day < first_day

        add_metric(by_day.setdefault(day, OverviewMetricsSchema()), event_type, count)

        if not (in_current or in_previous):
            continue
        add_metric(totals.current if in_current else totals.previous, event_type, count)

        # сообщения без ключа в разбивку по ключам не попадают
        if event_type == EventTypeEnum.DM_NO_KEYWORD.value:
            continue
        key_stats = by_key.setdefault(keyword_id,
                                      OverviewStatsSchema(current=OverviewMetricsSchema(),
                                                          previous=OverviewMetricsSchema()))
        add_metric(key_stats.current if in_current else key_stats.previous, event_type, count)

    keywords = account.funnel.keywords if account.funnel else []
    keys = []
    for k in keywords:
        stats = by_key.pop(k.id, None) or OverviewStatsSchema(current=OverviewMetricsSchema(),
                                                               previous=OverviewMetricsSchema())
        keys.append(AccountStatsKeySchema(keyword_id=k.id,
                                          name=k.name,
                                          description=k.description,
                                          link=k.link,
                                          is_active=k.is_active,
                                          current=stats.current,
                                          previous=stats.previous))
    # события, чей ключ удалён (keyword_id стал NULL), и ответы не по ключу
    for keyword_id, stats in by_key.items():
        keys.append(AccountStatsKeySchema(keyword_id=None,
                                          current=stats.current,
                                          previous=stats.previous))

    daily = []
    day = last_day
    while day >= first_day:
        daily.append(AccountStatsDaySchema(
            date=day,
            metrics=by_day.get(day) or OverviewMetricsSchema(),
            previous=by_day.get(day - timedelta(days=1)) or OverviewMetricsSchema(),
        ))
        day -= timedelta(days=1)

    return AccountStatsSchema(period=period_data,
                              totals=totals,
                              keys=keys,
                              daily=daily)


@accounts_panel_router.patch('/{account_id}/archive',
                             response_model=AccountListItemSchema)
async def patch_account_archive(account_id: int,
                                data: PatchAccountArchiveSchema,
                                admin: admin_dependency,
                                session: session_dependency,
                                tz: str = 'UTC'):
    """«В архив» / «Вернуть из архива». Повторный запрос с тем же значением ничего не меняет."""
    check_write_access(admin)
    resolve_period('7d', None, None, tz)
    account = await get_account_or_404(account_id, admin, session)

    if data.archived and account.archived_at is None:
        account.archived_at = datetime.now(tz=timezone.utc)
    elif not data.archived:
        account.archived_at = None

    await execute_and_catch_db_error(session.commit(),
                                     session,
                                     with_rollback=True)
    return await account_item(account, tz, session)


@accounts_panel_router.patch('/{account_id}/bot',
                             response_model=AccountListItemSchema)
async def patch_account_bot(account_id: int,
                            data: PatchAccountBotSchema,
                            admin: admin_dependency,
                            session: session_dependency,
                            tz: str = 'UTC'):
    """Тумблер «бот отвечает» = funnels.is_active. Воронки нет — создаётся."""
    check_write_access(admin)
    resolve_period('7d', None, None, tz)
    account = await get_account_or_404(account_id, admin, session)

    if account.funnel is None:
        account.funnel = Funnel()
    account.funnel.is_active = data.active

    await execute_and_catch_db_error(session.commit(),
                                     session,
                                     with_rollback=True)
    return await account_item(account, tz, session)


@accounts_panel_router.get('/{account_id}',
                           response_model=AccountCardSchema)
async def get_account_card(account_id: int,
                           admin: admin_dependency,
                           session: session_dependency,
                           tz: str = 'UTC'):
    """Подвкладка «Подключение»: строка списка + is_active, created_at, folder_id, profile_id."""
    check_read_access(admin)
    resolve_period('7d', None, None, tz)
    account = await get_account_or_404(account_id, admin, session)
    return await account_card(account, tz, session)


@accounts_panel_router.patch('/{account_id}',
                             response_model=AccountCardSchema)
async def patch_account_card(account_id: int,
                             data: PatchAccountCardSchema,
                             admin: admin_dependency,
                             session: session_dependency,
                             tz: str = 'UTC'):
    """
    Правка карточки: view_name, group_id, folder_id + profile_id (парой),
    threads_poll / comments_poll ({every, unit}), is_active (плановый опрос; меняет и status).
    Только переданные поля.
    404 — группы нет; 409 — профиль занят другим аккаунтом; 400 — профиля нет в папке;
    502 — Vision недоступен. Ответ — карточка, как в GET.
    """
    check_write_access(admin)
    resolve_period('7d', None, None, tz)
    account = await get_account_or_404(account_id, admin, session)
    fields = data.model_fields_set

    has_folder, has_profile = 'folder_id' in fields, 'profile_id' in fields
    if has_folder != has_profile or (has_folder and (data.folder_id is None or data.profile_id is None)):
        raise field_error(status.HTTP_400_BAD_REQUEST, 'profile_id',
                          'Папку и профиль Vision нужно выбрать вместе')

    if 'group_id' in fields and data.group_id is not None and data.group_id != account.group_id:
        await check_group_exists(data.group_id, session)

    if 'is_active' in fields and data.is_active is None:
        raise field_error(status.HTTP_400_BAD_REQUEST, 'is_active',
                          'Укажите, включён ли аккаунт')

    threads_interval = comments_interval = None
    if 'threads_poll' in fields:
        threads_interval = checked_poll_interval(data.threads_poll, 'threads_poll')
    if 'comments_poll' in fields:
        comments_interval = checked_poll_interval(data.comments_poll, 'comments_poll')

    profile_changed = ('folder_id' in fields
                       and (data.folder_id, data.profile_id) != (account.folder_id, account.profile_id))
    if profile_changed:
        await check_vision_profile(data.folder_id, data.profile_id, session,
                                   exclude_account_id=account.id)

    if 'view_name' in fields:
        account.view_name = data.view_name
    if 'group_id' in fields:
        account.group_id = data.group_id
    if profile_changed:
        account.folder_id = data.folder_id
        account.profile_id = data.profile_id
    if threads_interval is not None:
        account.threads_poll_interval = threads_interval
    if comments_interval is not None:
        account.comments_poll_interval = comments_interval
    if 'is_active' in fields:
        set_account_active(account, data.is_active)

    # гонка двух админов за один профиль — упрётся в uq_accounts_folder_profile
    try:
        await session.commit()
    except IntegrityError as ex:
        await session.rollback()
        if profile_conflict_from(ex):
            raise field_error(status.HTTP_409_CONFLICT, 'profile_id',
                              'Профиль только что занял другой аккаунт. Обновите список профилей')
        raise
    return await account_card(account, tz, session)

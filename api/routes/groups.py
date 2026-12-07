"""Группы аккаунтов (экран «Группы» админки)."""

from fastapi import APIRouter, HTTPException, Response, status

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from auth.scopes import ScopeEnum
from auth.utils import CurrentAdmin

from db.base import Account, AccountGroup
from db.queries import execute_and_catch_db_error

from utils.dependencies import admin_dependency, session_dependency
from utils.enums import ACCOUNT_NOT_PROBLEM_STATUSES
from utils.schemas import (CreateGroupSchema,
                           GroupAccountsSchema,
                           GroupRowSchema,
                           PatchGroupSchema,
                           clean_group_color,
                           clean_group_name)

from api.routes.overview import check_read_access, get_visible_accounts, resolve_period
from api.routes.accounts_panel import count_keys_7d


group_router = APIRouter(tags=['Groups'],
                         prefix='/groups')

GROUP_NOT_FOUND_DETAIL = 'Группа не найдена — возможно, её удалили'


# ---------------------------------------------------------------- helpers

def field_error(code: int, field: str | None, message: str) -> HTTPException:
    return HTTPException(status_code=code,
                         detail=message,
                         headers={'X-Error-Field': field} if field else None)


def check_superadmin(admin: CurrentAdmin):
    """Группы общие для всех админов — создавать, править и удалять их может суперадмин."""
    if not admin.is_superadmin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail='Недостаточно прав')


def check_accounts_write(admin: CurrentAdmin):
    if not admin.has_scope(ScopeEnum.ACCOUNTS_WRITE.value):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail='Недостаточно прав')


def checked(clean, value: str, field: str) -> str:
    try:
        return clean(value)
    except ValueError as ex:
        raise field_error(status.HTTP_400_BAD_REQUEST, field, str(ex))


async def get_group_or_404(group_id: int, session: AsyncSession) -> AccountGroup:
    group = await execute_and_catch_db_error(session.get(AccountGroup, group_id), session)
    if group is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail=GROUP_NOT_FOUND_DETAIL)
    return group


async def check_name_free(name: str, session: AsyncSession, exclude_id: int | None = None):
    # без учёта регистра; сравниваем в Python: lower() в Postgres зависит от локали
    # и может не понижать кириллицу
    rows = await execute_and_catch_db_error(
        session.execute(select(AccountGroup.id, AccountGroup.name)), session)
    key = name.casefold()
    if any(gid != exclude_id and n.casefold() == key for gid, n in rows.all()):
        raise field_error(status.HTTP_409_CONFLICT, 'name',
                          f'Группа «{name}» уже есть')


async def commit_group(group: AccountGroup, session: AsyncSession):
    """Commit; гонка двух одинаковых имён ловится unique на account_groups.name."""
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise field_error(status.HTTP_409_CONFLICT, 'name',
                          f'Группа «{group.name}» уже есть')


async def group_rows(groups: list[AccountGroup],
                     admin: CurrentAdmin,
                     tz: str,
                     session: AsyncSession) -> list[GroupRowSchema]:
    """Счётчики по видимым админу аккаунтам."""
    accounts = await get_visible_accounts(admin, session, include_archived=True)
    group_ids = {g.id for g in groups}
    active = [a for a in accounts if a.group_id in group_ids and a.archived_at is None]
    keys = await count_keys_7d([a.id for a in active], tz, session)

    stats = {gid: {'accounts_count': 0, 'archived_count': 0, 'problems_count': 0, 'keys_7d': 0}
             for gid in group_ids}
    for a in accounts:
        if a.group_id not in group_ids:
            continue
        row = stats[a.group_id]
        if a.archived_at is not None:
            row['archived_count'] += 1
            continue
        row['accounts_count'] += 1
        if a.status not in ACCOUNT_NOT_PROBLEM_STATUSES:
            row['problems_count'] += 1
        row['keys_7d'] += keys.get(a.id, 0)

    return [GroupRowSchema(id=g.id, name=g.name, color=g.color, **stats[g.id]) for g in groups]


async def group_row(group: AccountGroup, admin: CurrentAdmin, tz: str,
                    session: AsyncSession) -> GroupRowSchema:
    return (await group_rows([group], admin, tz, session))[0]


# ---------------------------------------------------------------- endpoints

@group_router.get('',
                  response_model=list[GroupRowSchema])
async def get_groups_table(admin: admin_dependency,
                           session: session_dependency,
                           tz: str = 'UTC'):
    """Таблица экрана «Группы», по id (порядок создания). Строки «Без группы» нет."""
    check_read_access(admin)
    resolve_period('7d', None, None, tz)   # проверка tz до запросов
    groups = await execute_and_catch_db_error(
        session.scalars(select(AccountGroup).order_by(AccountGroup.id)), session)
    return await group_rows(list(groups), admin, tz, session)


@group_router.post('',
                   response_model=GroupRowSchema,
                   status_code=status.HTTP_201_CREATED)
async def create_group(data: CreateGroupSchema,
                       admin: admin_dependency,
                       session: session_dependency,
                       tz: str = 'UTC'):
    """«+ Группа». 409 — название занято (без учёта регистра); 400 — цвет не из палитры."""
    check_superadmin(admin)
    resolve_period('7d', None, None, tz)
    name = checked(clean_group_name, data.name, 'name')
    color = checked(clean_group_color, data.color, 'color')
    await check_name_free(name, session)

    group = AccountGroup(name=name, color=color)
    session.add(group)
    await commit_group(group, session)
    await session.refresh(group)
    return await group_row(group, admin, tz, session)


@group_router.patch('/{group_id}',
                    response_model=GroupRowSchema)
async def patch_group(group_id: int,
                      data: PatchGroupSchema,
                      admin: admin_dependency,
                      session: session_dependency,
                      tz: str = 'UTC'):
    """Название и цвет, только изменённое. Ответ — обновлённая строка."""
    check_superadmin(admin)
    resolve_period('7d', None, None, tz)
    group = await get_group_or_404(group_id, session)

    if data.name is not None:
        name = checked(clean_group_name, data.name, 'name')
        if name != group.name:
            await check_name_free(name, session, exclude_id=group.id)
            group.name = name
    if data.color is not None:
        group.color = checked(clean_group_color, data.color, 'color')

    await commit_group(group, session)
    return await group_row(group, admin, tz, session)


@group_router.delete('/{group_id}',
                     status_code=status.HTTP_204_NO_CONTENT,
                     response_class=Response)
async def delete_group(group_id: int,
                       admin: admin_dependency,
                       session: session_dependency):
    """Удалить группу. Аккаунты остаются, их group_id становится NULL."""
    check_superadmin(admin)
    group = await get_group_or_404(group_id, session)

    await execute_and_catch_db_error(
        session.execute(update(Account).where(Account.group_id == group.id).values(group_id=None)),
        session, with_rollback=True)
    await execute_and_catch_db_error(
        session.execute(delete(AccountGroup).where(AccountGroup.id == group.id)),
        session, with_rollback=True)
    await execute_and_catch_db_error(session.commit(), session, with_rollback=True)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@group_router.post('/{group_id}/accounts',
                   response_model=GroupRowSchema)
async def add_accounts_to_group(group_id: int,
                                data: GroupAccountsSchema,
                                admin: admin_dependency,
                                session: session_dependency,
                                tz: str = 'UTC'):
    """
    Массовое добавление = перенос: прежняя группа аккаунт теряет.
    Всё или ничего: если хоть одного аккаунта нет (или он не виден админу) — 404, ничего не меняется.
    """
    check_accounts_write(admin)
    resolve_period('7d', None, None, tz)
    group = await get_group_or_404(group_id, session)

    ids = list(dict.fromkeys(data.account_ids))
    visible = {a.id for a in await get_visible_accounts(admin, session, include_archived=True)}
    missing = [i for i in ids if i not in visible]
    if missing:
        raise field_error(status.HTTP_404_NOT_FOUND, 'account_ids',
                          'Аккаунты не найдены: ' + ', '.join(map(str, missing)))

    await execute_and_catch_db_error(
        session.execute(update(Account).where(Account.id.in_(ids)).values(group_id=group.id)),
        session, with_rollback=True)
    await execute_and_catch_db_error(session.commit(), session, with_rollback=True)
    return await group_row(group, admin, tz, session)


@group_router.delete('/{group_id}/accounts/{account_id}',
                     response_model=GroupRowSchema)
async def remove_account_from_group(group_id: int,
                                    account_id: int,
                                    admin: admin_dependency,
                                    session: session_dependency,
                                    tz: str = 'UTC'):
    """Убрать аккаунт из группы (group_id → NULL). Аккаунт не в этой группе — тоже успех."""
    check_accounts_write(admin)
    resolve_period('7d', None, None, tz)
    group = await get_group_or_404(group_id, session)

    if not admin.can_see_account(account_id) or account_id not in {
            a.id for a in await get_visible_accounts(admin, session, include_archived=True)}:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail='Аккаунт не найден')

    await execute_and_catch_db_error(
        session.execute(update(Account)
                        .where(Account.id == account_id, Account.group_id == group.id)
                        .values(group_id=None)),
        session, with_rollback=True)
    await execute_and_catch_db_error(session.commit(), session, with_rollback=True)
    return await group_row(group, admin, tz, session)

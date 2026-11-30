"""Служебные ручки для разработки. Перед продом роутер можно просто не подключать."""

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, status

from sqlalchemy import select

from db.base import Account, AccountGroup, Funnel, Keyword
from db.queries import execute_and_catch_db_error

from utils.dependencies import admin_dependency, session_dependency
from utils.enums import KeywordMatchEnum


dev_router = APIRouter(tags=['Dev'],
                       prefix='/dev')


def _ts(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


TEST_GROUPS = [
    {'name': 'тест', 'color': '#8b7bff'},
    {'name': 'Тест 465763 · 1', 'color': '#8b7bff'},
    {'name': 'Тест 465763 · 2', 'color': '#3ddc97'},
    {'name': 'Тест 465763 · 3', 'color': '#f2b84b'},
]

# группа указывается по имени: id групп в другой БД могут отличаться
TEST_ACCOUNTS = [
    {
        'username': 'yashenkov.q',
        'view_name': None,
        'group': 'тест',
        'created_at': '2026-11-21 09:32:09.887463+03:00',
        'updated_at': '2026-11-21 09:32:09.887476+03:00',
        'last_comment_notification_at': '2026-11-23 06:02:50.186+03:00',
        'folder_id': 'dbb942b0-3068-4fbd-b2fd-1faeeb7fbb1e',
        'profile_id': '4bff709f-2157-4011-97c9-08976ff5dd36',
        # в исходных данных статус archived, но даты архива нет — архивируем на момент заливки
        'archived': True,
        'archived_at': None,
    },
    {'username': 'test_465763_1', 'view_name': 'Тестовый 1', 'group': 'Тест 465763 · 1'},
    {'username': 'test_465763_2', 'view_name': 'Тестовый 2', 'group': 'Тест 465763 · 2'},
    {'username': 'test_465763_3', 'view_name': 'Тестовый 3', 'group': 'Тест 465763 · 3'},
    {'username': 'test_465763_4', 'view_name': 'Тестовый 4', 'group': 'Тест 465763 · 1'},
    {
        'username': 'test_465763_5',
        'view_name': 'Тестовый 5',
        'group': 'Тест 465763 · 2',
        'archived': True,
        'archived_at': '2026-11-23 13:09:29.262484+03:00',
    },
    {'username': 'test_465763_6', 'view_name': 'Тестовый 6', 'group': None},
]

TEST_ACCOUNT_DEFAULTS = {
    'created_at': '2026-11-18 13:09:29.262484+03:00',
    'updated_at': '2026-11-25 13:09:29.262484+03:00',
    'last_comment_notification_at': None,
    'folder_id': None,
    'profile_id': None,
    'archived': False,
    'archived_at': None,
}


@dev_router.post('/seed_test_data')
async def seed_test_data(admin: admin_dependency,
                         session: session_dependency):
    """
    Заливает тестовые группы и аккаунты (у каждого аккаунта — пустая воронка).
    Повторный вызов ничего не дублирует: существующие группы (по имени)
    и аккаунты (по username) пропускаются.
    """
    if not admin.is_superadmin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail='Dont have permissions')

    now = datetime.now(tz=timezone.utc)

    groups_res = await execute_and_catch_db_error(session.scalars(select(AccountGroup)),
                                                  session)
    groups = {g.name: g for g in groups_res}

    created_groups = []
    for data in TEST_GROUPS:
        if data['name'] in groups:
            continue
        group = AccountGroup(**data)
        session.add(group)
        groups[data['name']] = group
        created_groups.append(data['name'])

    usernames = set(await execute_and_catch_db_error(
        session.scalars(select(Account.username).where(
            Account.username.in_([a['username'] for a in TEST_ACCOUNTS])
        )),
        session,
    ))

    created_accounts = []
    for raw in TEST_ACCOUNTS:
        data = {**TEST_ACCOUNT_DEFAULTS, **raw}
        if data['username'] in usernames:
            continue

        archived_at = _ts(data['archived_at']) or (now if data['archived'] else None)
        account = Account(
            username=data['username'],
            view_name=data['view_name'],
            group=groups[data['group']] if data['group'] else None,
            created_at=_ts(data['created_at']),
            updated_at=_ts(data['updated_at']),
            last_comment_notification_at=_ts(data['last_comment_notification_at']),
            folder_id=data['folder_id'],
            profile_id=data['profile_id'],
            archived_at=archived_at,
        )
        account.funnel = Funnel()
        session.add(account)
        created_accounts.append(data['username'])

    await execute_and_catch_db_error(session.commit(),
                                     session,
                                     with_rollback=True)

    return {
        'created_groups': created_groups,
        'created_accounts': created_accounts,
        'skipped_groups': [g['name'] for g in TEST_GROUPS if g['name'] not in created_groups],
        'skipped_accounts': [a['username'] for a in TEST_ACCOUNTS if a['username'] not in created_accounts],
    }


TEST_KEYWORDS = [
    {
        'name': 'Тест',
        'triggers': ['тест', 'test'],
        'match_mode': KeywordMatchEnum.EXACT.value,
    },
    {
        'name': 'Knees',
        'triggers': ['knee', 'knees', 'колени'],
        'match_mode': KeywordMatchEnum.CONTAINS.value,
    },
]


@dev_router.post('/add_funnel')
async def add_funnel(admin: admin_dependency,
                     session: session_dependency,
                     account_id: int = 1):
    """
    Тестовая воронка с двумя ключами для аккаунта (по умолчанию 1).

    Воронка 1:1 с аккаунтом: если она уже есть (например, создана при заливке
    аккаунтов), используется она. Ключи добавляются только те, которых
    в воронке ещё нет (по имени), — повторный вызов ничего не дублирует.
    """
    if not admin.is_superadmin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail='Dont have permissions')

    account = await execute_and_catch_db_error(session.get(Account, account_id),
                                               session)
    if account is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail=f'Account {account_id} not found')

    funnel = await execute_and_catch_db_error(
        session.scalar(select(Funnel).where(Funnel.account_id == account_id)),
        session,
    )
    funnel_created = funnel is None
    if funnel_created:
        funnel = Funnel(account_id=account_id)
        session.add(funnel)

    existing_names = {k.name for k in funnel.keywords} if not funnel_created else set()
    created_keywords = []
    for data in TEST_KEYWORDS:
        if data['name'] in existing_names:
            continue
        funnel.keywords.append(Keyword(**data, is_active=True))
        created_keywords.append(data['name'])

    await execute_and_catch_db_error(session.commit(),
                                     session,
                                     with_rollback=True)
    await session.refresh(funnel, ['keywords'])

    return {
        'funnel_id': funnel.id,
        'account_id': funnel.account_id,
        'funnel_created': funnel_created,
        'created_keywords': created_keywords,
        'is_active': funnel.is_active,
        'link': funnel.link,
        'comment_replies': funnel.comment_replies,
        'dm_replies': funnel.dm_replies,
        'keywords': [
            {
                'id': k.id,
                'name': k.name,
                'triggers': k.triggers,
                'match_mode': k.match_mode,
                'is_active': k.is_active,
            }
            for k in funnel.keywords
        ],
    }

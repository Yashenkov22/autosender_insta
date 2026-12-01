"""Подвкладка «Ключи» аккаунта: воронка, ключи, копирование ключей."""

from fastapi import APIRouter, HTTPException, status

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from auth.utils import CurrentAdmin

from db.base import Account, Funnel, Keyword
from db.queries import execute_and_catch_db_error

from utils.dependencies import admin_dependency, session_dependency
from utils.keywords import normalize
from utils.replies import (PLACEHOLDERS,
                           TEXT_MAX_LEN,
                           VARIANTS_MAX,
                           ReplyKind,
                           get_replies,
                           lock_funnel,
                           new_variant_id,
                           normalize_replies,
                           set_replies,
                           unknown_placeholders)
from utils.schemas import (CopyKeywordSchema,
                           CreateKeywordSchema,
                           FunnelRepliesSchema,
                           FunnelSchema,
                           KeywordSchema,
                           KeywordTemplateSchema,
                           PatchFunnelSchema,
                           PatchKeywordSchema,
                           clean_link,
                           ReplyVariantTextSchema,
                           clean_triggers)

from api.routes.overview import check_read_access, get_visible_accounts
from api.routes.accounts_panel import check_write_access, get_account_or_404


keywords_router = APIRouter(tags=['Keywords'])

TEMPLATES_LIMIT = 40
NAME_TAKEN_DETAIL = 'Ключ «{name}» уже есть у этого аккаунта'
KEYWORD_NOT_FOUND_DETAIL = 'Ключ не найден'


# ---------------------------------------------------------------- helpers

def keyword_item(keyword: Keyword) -> KeywordSchema:
    return KeywordSchema.model_validate(keyword)


def funnel_item(funnel: Funnel) -> FunnelSchema:
    return FunnelSchema(id=funnel.id,
                        account_id=funnel.account_id,
                        is_active=funnel.is_active,
                        link=funnel.link,
                        comment_replies=FunnelRepliesSchema(**normalize_replies(funnel.comment_replies)),
                        dm_replies=FunnelRepliesSchema(**normalize_replies(funnel.dm_replies)),
                        greeting_replies=FunnelRepliesSchema(**normalize_replies(funnel.greeting_replies)),
                        greeting_yes_replies=FunnelRepliesSchema(**normalize_replies(funnel.greeting_yes_replies)),
                        greeting_no_replies=FunnelRepliesSchema(**normalize_replies(funnel.greeting_no_replies)),
                        keywords=[keyword_item(k) for k in sorted(funnel.keywords, key=lambda k: k.id)])


def name_taken_error(name: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT,
                         detail=NAME_TAKEN_DETAIL.format(name=name),
                         headers={'X-Error-Field': 'name'})


def check_name_free(funnel: Funnel, name: str, exclude_id: int | None = None):
    """Имя ключа уникально внутри воронки без учёта регистра."""
    key = normalize(name)
    for k in funnel.keywords:
        if k.id != exclude_id and normalize(k.name) == key:
            raise name_taken_error(name)


async def get_or_create_funnel(account: Account, session: AsyncSession) -> Funnel:
    if account.funnel is None:
        account.funnel = Funnel(keywords=[])
        await execute_and_catch_db_error(session.commit(), session, with_rollback=True)
        await session.refresh(account.funnel, attribute_names=['keywords'])
    return account.funnel


async def commit_keyword(keyword: Keyword, session: AsyncSession) -> KeywordSchema:
    """Commit; гонка двух одинаковых имён ловится ограничением uq_keywords_funnel_name."""
    try:
        await session.commit()
    except IntegrityError as ex:
        await session.rollback()
        if 'uq_keywords_funnel_name' in str(ex.orig):
            raise name_taken_error(keyword.name)
        raise
    await session.refresh(keyword)
    return keyword_item(keyword)


async def get_visible_keyword_or_404(keyword_id: int,
                                     admin: CurrentAdmin,
                                     session: AsyncSession) -> tuple[Keyword, Account]:
    keyword = await execute_and_catch_db_error(session.get(Keyword, keyword_id), session)
    if keyword is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail=KEYWORD_NOT_FOUND_DETAIL)
    funnel = await execute_and_catch_db_error(session.get(Funnel, keyword.funnel_id), session)
    try:
        account = await get_account_or_404(funnel.account_id, admin, session)
    except HTTPException:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail=KEYWORD_NOT_FOUND_DETAIL)
    return keyword, account


def checked_triggers(triggers: list[str]) -> list[str]:
    """Пробелы, пустые слова и дубли без учёта регистра; пусто → 400."""
    try:
        return clean_triggers(triggers)
    except ValueError as ex:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail=str(ex),
                            headers={'X-Error-Field': 'triggers'})


def checked_link(link: str | None) -> str | None:
    """http(s), до 2048 символов, пустая строка → None; иначе 400 с текстом."""
    try:
        return clean_link(link)
    except ValueError as ex:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail=str(ex),
                            headers={'X-Error-Field': 'link'})


# ---------------------------------------------------------------- endpoints

@keywords_router.get('/accounts/{account_id}/funnel',
                     response_model=FunnelSchema)
async def get_account_funnel(account_id: int,
                             admin: admin_dependency,
                             session: session_dependency):
    """Вся подвкладка «Ключи» одним запросом. Воронки нет — создаётся пустая."""
    check_read_access(admin)
    account = await get_account_or_404(account_id, admin, session)
    funnel = await get_or_create_funnel(account, session)
    return funnel_item(funnel)


@keywords_router.patch('/accounts/{account_id}/funnel',
                       response_model=FunnelSchema)
async def patch_account_funnel(account_id: int,
                               data: PatchFunnelSchema,
                               admin: admin_dependency,
                               session: session_dependency):
    """
    Ссылка воронки — подставляется в {link}, если у ключа нет своей.
    null или пустая строка — убрать. Ответ — вся воронка, как в GET.
    """
    check_write_access(admin)
    account = await get_account_or_404(account_id, admin, session)
    funnel = await get_or_create_funnel(account, session)

    if 'link' in data.model_fields_set:
        funnel.link = checked_link(data.link)
        await execute_and_catch_db_error(session.commit(), session, with_rollback=True)
    return funnel_item(funnel)


@keywords_router.get('/keywords/templates',
                     response_model=list[KeywordTemplateSchema])
async def get_keyword_templates(admin: admin_dependency,
                                session: session_dependency,
                                q: str = '',
                                exclude_account_id: int | None = None):
    """Ключи-источники для копирования: по названию ключа или нику аккаунта, не больше 40."""
    check_read_access(admin)
    visible_ids = [a.id for a in await get_visible_accounts(admin, session, include_archived=True)]
    if exclude_account_id is not None:
        visible_ids = [i for i in visible_ids if i != exclude_account_id]
    if not visible_ids:
        return []

    query = (
        select(Keyword, Account.id, Account.username)
        .join(Funnel, Keyword.funnel_id == Funnel.id)
        .join(Account, Funnel.account_id == Account.id)
        .where(Account.id.in_(visible_ids))
        .order_by(Account.username, Keyword.id)
        .limit(TEMPLATES_LIMIT)
    )
    q = q.strip().lstrip('@')
    if q:
        pattern = '%' + q.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'
        query = query.where(or_(Keyword.name.ilike(pattern, escape='\\'),
                                Account.username.ilike(pattern, escape='\\')))

    result = await execute_and_catch_db_error(session.execute(query), session)
    return [KeywordTemplateSchema(id=k.id,
                                  name=k.name,
                                  description=k.description,
                                  triggers=k.triggers,
                                  match_mode=k.match_mode,
                                  account_id=acc_id,
                                  account_handle=username)
            for k, acc_id, username in result.all()]


@keywords_router.patch('/keywords/{keyword_id}',
                       response_model=KeywordSchema)
async def patch_keyword(keyword_id: int,
                        data: PatchKeywordSchema,
                        admin: admin_dependency,
                        session: session_dependency):
    """
    Тумблер ключа, слова, режим совпадения, своя ссылка (а также название и продукт).
    Только переданные поля. link: null — своей ссылки нет, берётся ссылка воронки.
    """
    check_write_access(admin)
    keyword, account = await get_visible_keyword_or_404(keyword_id, admin, session)

    fields = data.model_dump(exclude_unset=True)
    # null в обязательных полях — значит «не менять»
    for field in ('is_active', 'triggers', 'match_mode', 'name'):
        if fields.get(field, ...) is None:
            fields.pop(field)

    if 'triggers' in fields:
        fields['triggers'] = checked_triggers(fields['triggers'])
    if 'link' in fields:
        # null — убрать свою ссылку, бот возьмёт ссылку воронки
        fields['link'] = checked_link(fields['link'])
    if 'name' in fields:
        check_name_free(account.funnel, fields['name'], exclude_id=keyword.id)

    for field, value in fields.items():
        setattr(keyword, field, value)

    return await commit_keyword(keyword, session)


@keywords_router.post('/accounts/{account_id}/keywords',
                      response_model=KeywordSchema,
                      status_code=status.HTTP_201_CREATED)
async def create_keyword(account_id: int,
                         data: CreateKeywordSchema,
                         admin: admin_dependency,
                         session: session_dependency):
    """Новый ключ с нуля. Имя занято в воронке → 409."""
    check_write_access(admin)
    account = await get_account_or_404(account_id, admin, session)
    funnel = await get_or_create_funnel(account, session)
    check_name_free(funnel, data.name)

    keyword = Keyword(funnel_id=funnel.id,
                      name=data.name,
                      description=data.description,
                      triggers=checked_triggers(data.triggers),
                      match_mode=data.match_mode,
                      is_active=True)
    session.add(keyword)
    return await commit_keyword(keyword, session)


@keywords_router.post('/accounts/{account_id}/keywords/copy',
                      response_model=KeywordSchema,
                      status_code=status.HTTP_201_CREATED)
async def copy_keyword(account_id: int,
                       data: CopyKeywordSchema,
                       admin: admin_dependency,
                       session: session_dependency):
    """
    Копия чужого ключа в воронку аккаунта: name, description, triggers, match_mode.
    link пустой (ссылка у аккаунта своя), ключ включён, copied_from_id = источник.
    """
    check_write_access(admin)
    account = await get_account_or_404(account_id, admin, session)
    try:
        source, _ = await get_visible_keyword_or_404(data.source_keyword_id, admin, session)
    except HTTPException:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail='Ключ-источник не найден',
                            headers={'X-Error-Field': 'source_keyword_id'})

    funnel = await get_or_create_funnel(account, session)
    check_name_free(funnel, source.name)

    keyword = Keyword(funnel_id=funnel.id,
                      name=source.name,
                      description=source.description,
                      triggers=list(source.triggers),
                      match_mode=source.match_mode,
                      link=None,
                      is_active=True,
                      copied_from_id=source.id)
    session.add(keyword)
    return await commit_keyword(keyword, session)


# ---------------------------------------------------------------- варианты ответов

VARIANT_NOT_FOUND_DETAIL = 'Вариант ответа не найден'


def reply_error(code: int, detail: str) -> HTTPException:
    return HTTPException(status_code=code, detail=detail, headers={'X-Error-Field': 'text'})


def checked_reply_text(kind: ReplyKind, text: str, replies: dict, exclude_id: str | None = None) -> str:
    text = text.strip()
    if not text:
        raise reply_error(status.HTTP_400_BAD_REQUEST, 'Текст ответа не может быть пустым')
    if len(text) > TEXT_MAX_LEN[kind]:
        raise reply_error(status.HTTP_400_BAD_REQUEST,
                          f'Текст длиннее {TEXT_MAX_LEN[kind]} символов')
    unknown = unknown_placeholders(text)
    if unknown:
        allowed = ', '.join('{' + p + '}' for p in PLACEHOLDERS)
        raise reply_error(status.HTTP_400_BAD_REQUEST,
                          f'Неизвестная подстановка {", ".join("{" + u + "}" for u in unknown)}. '
                          f'Можно: {allowed}')
    key = normalize(text)
    if any(v['id'] != exclude_id and normalize(v['text']) == key for v in replies['variants']):
        raise reply_error(status.HTTP_409_CONFLICT, 'Такой вариант ответа уже есть')
    return text


async def locked_account_funnel(account_id: int,
                                admin: CurrentAdmin,
                                session: AsyncSession) -> Funnel:
    account = await get_account_or_404(account_id, admin, session)
    funnel = await get_or_create_funnel(account, session)
    return await execute_and_catch_db_error(lock_funnel(funnel.id, session), session)


async def save_replies(funnel: Funnel, kind: ReplyKind, replies: dict,
                       session: AsyncSession) -> FunnelRepliesSchema:
    set_replies(funnel, kind, replies)
    await execute_and_catch_db_error(session.commit(), session, with_rollback=True)
    return FunnelRepliesSchema(**replies)


def find_variant(replies: dict, variant_id: str) -> dict:
    for v in replies['variants']:
        if v['id'] == variant_id:
            return v
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=VARIANT_NOT_FOUND_DETAIL)


@keywords_router.post('/accounts/{account_id}/funnel/replies/{kind}',
                      response_model=FunnelRepliesSchema,
                      status_code=status.HTTP_201_CREATED)
async def add_reply_variant(account_id: int,
                            kind: ReplyKind,
                            data: ReplyVariantTextSchema,
                            admin: admin_dependency,
                            session: session_dependency):
    """
    Добавить вариант ответа. kind: comment — «Ответ под комментарием», dm — сообщение
    в директ по ключу, greeting / greeting_yes / greeting_no — «Воронка директа»:
    приветствие с вопросом и ответы на «да» / «нет». Ответ — весь блок вариантов.
    """
    check_write_access(admin)
    funnel = await locked_account_funnel(account_id, admin, session)
    replies = get_replies(funnel, kind)
    if len(replies['variants']) >= VARIANTS_MAX:
        await session.rollback()
        raise reply_error(status.HTTP_400_BAD_REQUEST, f'Вариантов не больше {VARIANTS_MAX}')
    try:
        text = checked_reply_text(kind, data.text, replies)
    except HTTPException:
        await session.rollback()
        raise
    replies['variants'].append({'id': new_variant_id(), 'text': text, 'sent': 0})
    return await save_replies(funnel, kind, replies, session)


@keywords_router.patch('/accounts/{account_id}/funnel/replies/{kind}/{variant_id}',
                       response_model=FunnelRepliesSchema)
async def edit_reply_variant(account_id: int,
                             kind: ReplyKind,
                             variant_id: str,
                             data: ReplyVariantTextSchema,
                             admin: admin_dependency,
                             session: session_dependency):
    """Правка текста варианта. Изменился текст — счётчик sent обнуляется (это уже другой ответ)."""
    check_write_access(admin)
    funnel = await locked_account_funnel(account_id, admin, session)
    replies = get_replies(funnel, kind)
    try:
        variant = find_variant(replies, variant_id)
        text = checked_reply_text(kind, data.text, replies, exclude_id=variant_id)
    except HTTPException:
        await session.rollback()
        raise
    if text != variant['text']:
        variant['text'] = text
        variant['sent'] = 0
    return await save_replies(funnel, kind, replies, session)


@keywords_router.delete('/accounts/{account_id}/funnel/replies/{kind}/{variant_id}',
                        response_model=FunnelRepliesSchema)
async def delete_reply_variant(account_id: int,
                               kind: ReplyKind,
                               variant_id: str,
                               admin: admin_dependency,
                               session: session_dependency):
    """Удалить вариант. Ответ — оставшийся блок вариантов."""
    check_write_access(admin)
    funnel = await locked_account_funnel(account_id, admin, session)
    replies = get_replies(funnel, kind)
    try:
        find_variant(replies, variant_id)
    except HTTPException:
        await session.rollback()
        raise
    replies['variants'] = [v for v in replies['variants'] if v['id'] != variant_id]
    replies['recent'] = [r for r in replies['recent'] if r != variant_id]
    return await save_replies(funnel, kind, replies, session)

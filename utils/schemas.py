from datetime import date, datetime, timedelta

from typing import Optional, Literal

# from enum import Enum

from pydantic import BaseModel, Field, ConfigDict, model_validator

from fastapi import HTTPException

from pydantic.alias_generators import to_camel

from utils.enums import GroupColorEnum, CoffeeStatusEnum, MessageStatusEnum, MessageTypeEnum, ThreadColorEnum, AIModelEnum, LanguageEnum, ScenarioEvaluationType, CoffeeStepLogSchema



# class MessageTypeEnum(str, Enum):
#     TEXT = "text"
#     VIDEO = "video"
#     PHOTO = "photo"
#     AUDIO = "audio"
#     AUDIOMESSAGE = "audiomessage"
#     VIDEOMESSAGE = "videomessage"


# class MessageStatusEnum(str, Enum):
#     SENT = "sent"
#     DELIVERED = "delivered"
#     READ = "read"


class PhotoSchema(BaseModel):
    url: str


class BaseUserSchema(BaseModel):
    name: str
    age: int | None = Field(default=None)
    city: str | None = Field(default=None)
    country: str | None = Field(default=None)
    about: str | None = Field(default=None)
    photos: list[PhotoSchema] | None = Field(default=None)
    main_photo: PhotoSchema | None = Field(default=None)

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
    )


class UpdateUserSchema(BaseModel):
    name: Optional[str] = None
    age: Optional[int] = None
    city: Optional[str] = None
    country: Optional[str] = None
    about: Optional[str] = None
    # photos: list[PhotoSchema] | None = Field(default=None)
    # main_photo: PhotoSchema | None = Field(default=None)

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
    )


class NotificationsSchema(BaseModel):
    message_notifications: bool = Field(alias='newMessages')

    model_config = ConfigDict(
        populate_by_name=True,
        serialize_by_alias=True
    )


class DetailUserSchema(BaseUserSchema):
    id: int
    # test
    is_online: bool| None = Field(default=None)
    is_premium: bool| None = Field(default=None)
    is_vip: bool| None = Field(default=None)
    #
    is_new: bool | None = Field(default=None)
    telegram_username: str | None = Field(default=None)
    notifications: NotificationsSchema | None = Field(default=None)
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class BaseChatSchema(BaseModel):
    id: int
    # participants: list[DetailUserSchema] = Field(validation_alias='users')
    # participants: list[int]
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )


class BaseParticipantSchema(BaseModel):
    id: int
    name: str
    photo: str | None = Field(default=None)
    is_online: bool = Field(default=True)

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )


class DetailViewChatSchema(BaseChatSchema):
    participants: list[int]


class ListVeiwChatSchema(BaseChatSchema):
    participant: Optional[BaseParticipantSchema] | None = Field(default=None)


class BaseMessageSchema(BaseModel):
    text: str
    type: MessageTypeEnum = Field(default=MessageTypeEnum.TEXT)
    reply_to_id: int | None = Field(default=None)

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )


class AddMessageSchema(BaseMessageSchema):
    pass


class FirstScenarioStepSchema(BaseModel):
    last_send_time: datetime | None = Field(default=None)
    photo_list: list | None = Field(default=None)


class CoffeeLogStepSchema(BaseModel):
    status: str = Field(default=CoffeeStepLogSchema.WAITING)
    result: str | None = Field(default=None)
    # photo_data: FirstScenarioStepSchema | None = Field(default=None)


class PreparingDataSchema(BaseModel):
    photo_list: list[int] = Field(default_factory=list)
    last_send_time: datetime | None = None


class CoffeeStateSchema(BaseModel):
    status: CoffeeStatusEnum
    current_step: int
    is_scenario_step: bool
    preparing_data: PreparingDataSchema = Field(default_factory=PreparingDataSchema)
    logs: dict[str, CoffeeLogStepSchema] # key - step_1/2/3/4 or preparing_data


class DetailMessageSchema(BaseMessageSchema):
    id: int
    chat_id: int
    sender_id: int
    created_at: datetime
    updated_at: datetime
    reactions: str | None = Field(default=None)
    is_read: bool = Field(default=False)
    status: MessageStatusEnum = Field(default=MessageStatusEnum.APPROVED)




class CreateAccountSchema(BaseModel):
    username: str = Field(min_length=1)
    password: str | None = None
    view_name: str | None = None
    utc: str | None = None              # ключ из utc_timezones, напр. 'Europe/Moscow'
    group_id: int | None = None
    # профиль Vision: передаются вместе или не передаются вовсе
    folder_id: str | None = None
    profile_id: str | None = None

    @model_validator(mode='after')
    def check_fields(self):
        self.username = self.username.strip().lstrip('@').strip().lower()
        if self.view_name is not None:
            self.view_name = self.view_name.strip() or None
        if not self.username:
            raise ValueError('username is empty')
        if (self.folder_id is None) != (self.profile_id is None):
            raise ValueError('folder_id and profile_id must be passed together')
        return self



class CreateMessageSchema(BaseModel):
    message_type: Literal['text', 'photo', 'video', 'audio']
    account_id: int
    text: str
    thread_id: str
    attachment: Optional[dict]


class AccountThread(BaseModel):
    id: str
    thread_id: str
    guest_id: int
    guest_username: str
    last_activity: str
    pending_msgs: int


class AccountSchema(BaseModel):
    id: str
    username: str
    insta_id: str
    is_active: str
    created_at: datetime
    updated_at: datetime
    threads: list[AccountThread]


class NewAccountSchema(BaseModel):
    id: int
    username: str
    view_name: str | None
    fullname: str | None = Field(default=None)
    utc: dict | None = Field(default=None)
    # insta_id: str
    created_at: datetime
    updated_at: datetime
    photo_url: str | None = Field(default=None)
    is_active: bool
    is_hidden: bool
    parse_whole_thread_list: bool
    thread_count: int
    has_unread: bool
    has_error: bool
    information: str | None = Field(default=None)
    folder_id: str | None
    profile_id: str | None


class PatchAccountSchema(BaseModel):
    account_id: int
    is_active: bool


class PatchInformationAccountSchema(BaseModel):
    account_id: int
    information: str


class PatchPhotoAccountSchema(BaseModel):
    account_id: int
    media_url: str

class CreateCoffeeScenarioPhotoSchema(PatchPhotoAccountSchema):
    media_url: str
    purpose: Literal['before', 'after']

class CreateCoffeeHomePhotoSchema(PatchPhotoAccountSchema):
    # media_url: str
    purpose: Literal['home_photo']
    name: str | None = Field(default=None)
    description: str | None = Field(default=None)


class PatchViewNameAccountSchema(BaseModel):
    account_id: int
    view_name: str


class PatchUtcZoneAccountSchema(BaseModel):
    account_id: int
    utc: str


class PatchHiddenMarkAccountSchema(BaseModel):
    account_id: int


class ThreadSchema(BaseModel):
    id: int
    account_id: int | None
    account_name: str
    user_name: str
    has_unread: bool
    last_activity: str
    color_level: str
    is_pinned: bool
    is_approved: bool
    is_blocked: bool
    proccess_block: bool


class EditThreadColorLevelSchema(BaseModel):
    thread_id: int
    color_level: ThreadColorEnum


class EditThreadUnreadMarkSchema(BaseModel):
    thread_id: int


class EditThreadPinMarkSchema(BaseModel):
    thread_id: int


class EditThreadAIModelSchema(BaseModel):
    thread_id: int
    ai_model: AIModelEnum


class EditThreadAITemperatureSchema(BaseModel):
    thread_id: int
    ai_temperature: float


class EditThreadFullParseSchema(BaseModel):
    thread_id: int
    marker: Literal['activate', 'pause', 'delete', 'complete']


class EditThreadLanguageSchema(BaseModel):
    thread_id: int
    language: LanguageEnum


class EditThreadNotesSchema(BaseModel):
    thread_id: int
    notes: str | None


class AttachmentSchema(BaseModel):
    media_type: str
    media_url: str


class MessageSchema(BaseModel):
    id: int
    role: str
    content: str
    translated_content: str | None = Field(default=None)
    ts: str
    modStatus: str
    attachments: list[AttachmentSchema] | None




class AccountInformationSchema(BaseModel):
    photo_url: str | None
    information: str | None
    username: str | None = Field(default=None)
    full_name: str | None = Field(default=None)
    account_id: int


class UserInformationSchema(BaseModel):
    photo_url: str | None
    information: dict | str | None
    insta_link: str | None
    username: str | None = Field(default=None)
    full_name: str | None = Field(default=None)


#
class DetailThreadSchema(BaseModel):
    thread_name: str
    is_approved: bool
    message_count: int
    ai_model: str
    ai_temperature: float
    language: str
    # full_parse: bool
    account_information: AccountInformationSchema | None
    user_information: UserInformationSchema | None
    context: str | None
    notes: str | None
    messages: list[MessageSchema]
    oldest_message_id: int | None
    coffee_state: CoffeeStateSchema | None


class UpdateProfileDataSchema(BaseModel):
    account_id: int
    folder_id: str
    profile_id: str
# class DetailThreadSchema(BaseModel):
#     thread_name: str
#     message_count: int
#     account_photo_url: str | None
#     user_photo_url: str | None
#     user_information: dict | None
#     user_insta_link: str | None
#     account_information: str | None
#     context: str | None
#     messages: list[MessageSchema]


class AttachmentListSchema(BaseModel):
    ts: str
    sender: str
    attachment: AttachmentSchema


#     # {
#     #     1 | priority: {
#     #         'action' : 'str', описание | действие
#     #         'status': '?', ['не выполнено', 'в процессе', 'выполнено']
#     #         'result': 'str' | {'key': 'value'}
#     #     },
#     #     2 | priority: {
#     #         'action' : 'str', описание | действие
#     #         'status': '?', ['не выполнено', 'в процессе', 'выполнено']
#     #         'result': 'str' | {'key': 'value'}
#     #     },
#     # }

# class ScenarioStepDetailSchema(BaseModel):
#     action: str
#     status: str
#     result: str | dict

# class ScenarioStepSchema(BaseModel):
#     id: int



class CreateScenarioSchema(BaseModel):
    name: str
    description: str | None = Field(default=None)


class CreateScenarioStepSchema(BaseModel):
    scenario_id: int
    order: int
    name: str
    instruction: str


class CreateScenarioEvaluationSchema(BaseModel):
    scenario_id: int
    question: str
    type: ScenarioEvaluationType
    choices: dict | list | None = Field(default=None)



class EvaluationCondition(BaseModel):
    evaluation_id: int
    value: str
    operator: str
    min_probability: float


class AddNewTransitionSchema(BaseModel):
    step_from_id: int
    step_to_id: int | None
    evaluation_conditions: list[EvaluationCondition]


class CoffeeScenarioPhotoSchema(BaseModel):
    account_id: int
    purpose: str
    photo: dict


class DetailCofeeScenarioPhotoSchema(BaseModel):
    id: int
    media_url: str
    purpose: Literal['before', 'after', 'home_photo']
    name: str | None = Field(default=None)
    description: str | None = Field(default=None)



class ListThreadElementSchema(ThreadSchema):
    coffee_state: CoffeeStateSchema | None


class GeneratedAnswerSchema(BaseModel):
    text: str | None = Field(default=None)
    attachment: dict | None = Field(default=None)
    home_photo_id : int | None = Field(default=None)

# ===================== админка: обзор =====================

class OverviewMetricsSchema(BaseModel):
    """Счётчики за период. Проценты и стрелки фронт считает сам из current/previous."""
    keys_comment: int = 0    # ключ написан в комментарии
    keys_dm: int = 0         # ключ написан сразу в директ
    no_keyword: int = 0      # сообщение в директ без ключа
    comment_replies_sent: int = 0  # бот ответил под комментарием
    replies_sent: int = 0    # бот отправил в директ
    user_replied: int = 0    # человек ответил боту
    not_delivered: int = 0   # не доставлено
    links_sent: int = 0      # бот выдал ссылку


class OverviewStatsSchema(BaseModel):
    current: OverviewMetricsSchema
    previous: OverviewMetricsSchema


class OverviewPeriodSchema(BaseModel):
    date_from: datetime      # начало текущего периода (включительно)
    date_to: datetime        # конец текущего периода (не включительно)
    prev_from: datetime      # начало прошлого периода такой же длины
    prev_to: datetime
    tz: str


class OverviewAccountRowSchema(OverviewStatsSchema):
    id: int
    username: str
    photo_url: Optional[str] = None
    status: str
    group_id: Optional[int] = None
    archived_at: Optional[datetime] = None


class OverviewGroupRowSchema(OverviewStatsSchema):
    id: Optional[int] = None         # None — «Без группы»
    name: str
    color: str
    # source: Optional[str] = None
    # influa_cluster: Optional[str] = None
    accounts_count: int
    accounts: list[OverviewAccountRowSchema]


class OverviewSchema(BaseModel):
    period: OverviewPeriodSchema
    totals: OverviewStatsSchema
    # «Все группы»: строки групп (аккаунты внутри для разворачивания), accounts = None.
    # Одна группа: groups = None, accounts — аккаунты группы.
    groups: Optional[list[OverviewGroupRowSchema]] = None
    accounts: Optional[list[OverviewAccountRowSchema]] = None


class OverviewGroupMenuItemSchema(BaseModel):
    id: Optional[int] = None         # None — «Без группы»
    name: str
    color: str
    accounts_count: int


class OverviewGroupMenuSchema(BaseModel):
    total: int                       # «Все группы · N»
    groups: list[OverviewGroupMenuItemSchema]


# ===================== админка: группы =====================

GROUP_COLORS = tuple(c.value for c in GroupColorEnum)


def clean_group_name(name: str) -> str:
    name = name.strip()
    if not name:
        raise ValueError('Название группы не может быть пустым')
    return name


def clean_group_color(color: str) -> str:
    color = color.lower()
    if color not in GROUP_COLORS:
        raise ValueError(f'Цвет только из палитры: {", ".join(GROUP_COLORS)}')
    return color


class CreateGroupSchema(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    color: str = GroupColorEnum.VIOLET.value     # из GroupColorEnum; проверяет ручка


class PatchGroupSchema(BaseModel):
    """Только изменённые поля."""
    name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    color: Optional[str] = None                  # из GroupColorEnum; проверяет ручка


class GroupRowSchema(BaseModel):
    """Строка таблицы экрана «Группы»."""
    id: int
    name: str
    color: str
    accounts_count: int               # активные аккаунты (без архивных)
    archived_count: int               # архивные
    problems_count: int               # активные со status <> 'ok'
    keys_7d: int                      # keyword_comment + keyword_dm за 7 суток по активным


class GroupAccountsSchema(BaseModel):
    account_ids: list[int] = Field(min_length=1, max_length=1000)


class GroupSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    color: str
    created_at: datetime


# ===================== админка: аккаунты =====================

class AccountListItemSchema(BaseModel):
    """Строка левого списка «Аккаунты» и шапка карточки."""
    id: int
    username: str
    view_name: Optional[str] = None
    photo_url: Optional[str] = None
    group_id: Optional[int] = None
    status: str                       # ok / warning / error / disable
    archived_at: Optional[datetime] = None
    is_active: bool                   # ходят ли воркеры в аккаунт (не путать с bot_active)
    bot_active: bool                  # тумблер «бот отвечает» = funnels.is_active
    keys_7d: int                      # keyword_comment + keyword_dm за 7 дней (у архивных — 0)


class AccountStatsKeySchema(OverviewStatsSchema):
    keyword_id: Optional[int] = None  # None — события без ключа (ключ удалён или ответ не по ключу)
    name: Optional[str] = None
    description: Optional[str] = None # продукт
    link: Optional[str] = None
    is_active: Optional[bool] = None


class AccountStatsDaySchema(BaseModel):
    date: date
    metrics: OverviewMetricsSchema
    previous: OverviewMetricsSchema   # предыдущие сутки


class AccountStatsSchema(BaseModel):
    period: OverviewPeriodSchema
    totals: OverviewStatsSchema
    keys: list[AccountStatsKeySchema]
    daily: list[AccountStatsDaySchema]  # свежие сутки первыми


POLL_UNITS = {'minutes': 60, 'hours': 3600, 'days': 86400}   # единица -> секунд


class PollIntervalSchema(BaseModel):
    """Периодичность фонового опроса: {"every": 2, "unit": "hours"}."""
    every: int
    unit: str                         # minutes / hours / days — проверяет ручка (400 с текстом)

    def to_timedelta(self) -> timedelta:
        return timedelta(seconds=self.every * POLL_UNITS[self.unit])

    @classmethod
    def from_timedelta(cls, value: timedelta) -> 'PollIntervalSchema':
        """Самая крупная единица, на которую интервал делится нацело (120 минут -> 2 hours)."""
        seconds = int(value.total_seconds())
        for unit in ('days', 'hours'):
            if seconds and seconds % POLL_UNITS[unit] == 0:
                return cls(every=seconds // POLL_UNITS[unit], unit=unit)
        return cls(every=seconds // 60, unit='minutes')


class AccountCardSchema(AccountListItemSchema):
    """Подвкладка «Подключение»: строка списка плюс поля карточки."""
    created_at: Optional[datetime] = None
    folder_id: Optional[str] = None
    profile_id: Optional[str] = None
    threads_poll: PollIntervalSchema  # как часто парсить чаты
    comments_poll: PollIntervalSchema # как часто парсить комментарии
    threads_polled_at: Optional[datetime] = None   # когда последний раз ставился парсинг чатов
    comments_polled_at: Optional[datetime] = None


class PatchAccountCardSchema(BaseModel):
    """
    Только изменённые поля. view_name: null или пустая строка — сбросить;
    group_id: null — «без группы»; folder_id и profile_id — только парой.
    """
    view_name: Optional[str] = Field(default=None, max_length=255)
    group_id: Optional[int] = None
    folder_id: Optional[str] = Field(default=None, min_length=1)
    profile_id: Optional[str] = Field(default=None, min_length=1)
    threads_poll: Optional[PollIntervalSchema] = None
    comments_poll: Optional[PollIntervalSchema] = None
    is_active: Optional[bool] = None  # ходят ли воркеры в аккаунт; null — 400 (проверяет ручка)

    @model_validator(mode='after')
    def check_fields(self):
        if self.view_name is not None:
            self.view_name = self.view_name.strip() or None
        # пару folder_id + profile_id проверяет ручка — чтобы отдать 400 с текстом
        return self


class PatchAccountArchiveSchema(BaseModel):
    archived: bool


class PatchAccountBotSchema(BaseModel):
    active: bool


# ===================== админка: добавление аккаунта =====================

class VisionFolderSchema(BaseModel):
    folder_id: str
    folder_name: str
    folder_icon: Optional[str] = None
    folder_color: Optional[str] = None


class VisionProfileSchema(BaseModel):
    profile_id: str
    folder_id: str
    profile_name: str
    # в Vision это UUID пользовательского статуса или null, а не название
    profile_status: Optional[str | list] = None
    running: Optional[bool] = None
    is_taken: bool                       # профиль уже привязан к аккаунту
    taken_by_username: Optional[str] = None


class UtcZoneSchema(BaseModel):
    value: str                           # 'Europe/Moscow' — передавать в utc
    label: str                           # 'Europe/Moscow - UTC+03:00'
    offset: str                          # 'UTC+03:00'


# ===================== админка: подвкладка «Ключи» =====================

KEYWORD_TRIGGERS_MAX = 100


def clean_triggers(triggers: list[str]) -> list[str]:
    """Обрезает пробелы, убирает пустые и дубли без учёта регистра (первое написание остаётся)."""
    from utils.keywords import normalize

    result, seen = [], set()
    for t in triggers:
        t = (t or '').strip()
        if not t:
            continue
        key = normalize(t)
        if key in seen:
            continue
        seen.add(key)
        result.append(t)
    if not result:
        raise ValueError('Нужно хотя бы одно слово')
    if len(result) > KEYWORD_TRIGGERS_MAX:
        raise ValueError(f'Слов не больше {KEYWORD_TRIGGERS_MAX}')
    return result


def clean_name(name: str) -> str:
    name = name.strip()
    if not name:
        raise ValueError('Название не может быть пустым')
    return name


class ReplyVariantSchema(BaseModel):
    id: str                           # стабильный id варианта (правка текста его не меняет)
    text: str
    sent: int = 0                     # сколько раз бот отправил этот вариант


class FunnelRepliesSchema(BaseModel):
    variants: list[ReplyVariantSchema] = []   # в порядке добавления: A, B, C...
    recent: list[str] = []                    # id последних отправленных, свежие первыми


class ReplyVariantTextSchema(BaseModel):
    """Тело добавления и правки варианта ответа."""
    text: str = Field(min_length=1, max_length=2200)


class KeywordSchema(BaseModel):
    """Ключ в том виде, в каком он лежит в funnel.keywords."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: Optional[str] = None
    triggers: list[str]
    match_mode: str                   # exact / contains / fuzzy
    link: Optional[str] = None
    is_active: bool
    copied_from_id: Optional[int] = None


class FunnelSchema(BaseModel):
    id: int
    account_id: int
    is_active: bool                   # тот же флаг, что тумблер «бот отвечает»
    link: Optional[str] = None
    comment_replies: FunnelRepliesSchema
    dm_replies: FunnelRepliesSchema
    greeting_replies: FunnelRepliesSchema       # «Воронка директа»: приветствие с вопросом
    greeting_yes_replies: FunnelRepliesSchema   # ответ на «да»
    greeting_no_replies: FunnelRepliesSchema    # ответ на «нет»
    keywords: list[KeywordSchema]     # по порядку создания


class CreateKeywordSchema(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: Optional[str] = Field(default=None, max_length=255)
    triggers: list[str] = []
    match_mode: Literal['exact', 'contains', 'fuzzy'] = 'contains'

    @model_validator(mode='after')
    def clean(self):
        self.name = clean_name(self.name)
        if self.description is not None:
            self.description = self.description.strip() or None
        # слов не дали — триггером служит само название;
        # чистка слов (clean_triggers) — в ручке, чтобы отдать 400 с понятным текстом
        if not any((t or '').strip() for t in self.triggers):
            self.triggers = [self.name]
        return self


LINK_MAX_LEN = 2048                   # как у funnels.link / keywords.link


def clean_link(link: Optional[str]) -> Optional[str]:
    """
    Ссылка для {link}: только http(s), до 2048 символов. Пустая строка → None
    (иначе {link} подставит пустоту вместо отката на ссылку воронки).
    """
    from urllib.parse import urlsplit

    if link is None:
        return None
    link = link.strip()
    if not link:
        return None
    if len(link) > LINK_MAX_LEN:
        raise ValueError(f'Ссылка длиннее {LINK_MAX_LEN} символов')
    if any(ch.isspace() for ch in link):
        raise ValueError('В ссылке не должно быть пробелов')
    parts = urlsplit(link)
    if parts.scheme.lower() not in ('http', 'https') or not parts.netloc:
        raise ValueError('Ссылка должна начинаться с http:// или https://')
    return link


class PatchFunnelSchema(BaseModel):
    """Ссылка воронки: null или пустая строка — убрать. is_active — через PATCH /accounts/{id}/bot."""
    link: Optional[str] = None


class PatchKeywordSchema(BaseModel):
    """Все поля необязательные: шлём только изменённое."""
    is_active: Optional[bool] = None
    link: Optional[str] = None        # null — своей ссылки нет, берётся ссылка воронки
    triggers: Optional[list[str]] = None
    match_mode: Optional[Literal['exact', 'contains', 'fuzzy']] = None
    name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    description: Optional[str] = Field(default=None, max_length=255)

    @model_validator(mode='after')
    def clean(self):
        if self.name is not None:
            self.name = clean_name(self.name)
        if self.description is not None:
            self.description = self.description.strip() or None
        return self


class CopyKeywordSchema(BaseModel):
    source_keyword_id: int


class KeywordTemplateSchema(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    triggers: list[str]
    match_mode: str
    account_id: int
    account_handle: str               # username аккаунта-источника

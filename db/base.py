import enum

from datetime import timedelta

from sqlalchemy import (Column,
                        Integer,
                        String,
                        DATETIME,
                        ForeignKey,
                        Text,
                        Float,
                        DateTime,
                        TIMESTAMP,
                        BLOB,
                        JSON,
                        BigInteger,
                        Table,
                        Boolean,
                        Index,
                        Enum,
                        UniqueConstraint,
                        Time,
                        Interval,
                        text as sa_text)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.ext.automap import automap_base
from sqlalchemy.ext.asyncio import (create_async_engine,
                                    AsyncSession,
                                    async_sessionmaker)
from sqlalchemy.orm import relationship, declarative_base
from sqlalchemy import select, func
from sqlalchemy.orm import column_property

from utils.enums import (AIModelEnum,
                         LanguageEnum,
                         MessageStatusEnum,
                         MessageTypeEnum,
                         SessionStatusEnum,
                         ThreadColorEnum,
                         ScenarioStatus,
                         ScenarioEvaluationType,
                         GroupSourceEnum,
                         AccountStatusEnum,
                         KeywordMatchEnum,
                         EventLevelEnum,
                         ThreadFunnelStateEnum)

from config import db_url


Base = declarative_base()
# Base = automap_base()


class InstaUser(Base):
    __tablename__ = 'users'
    
    id = Column(BigInteger,
                primary_key=True,
                index=True)
    insta_id = Column(String,
                      nullable=True,
                      default=None)
    username = Column(String,
                      nullable=True,
                      default=None)
    full_name = Column(String,
                      nullable=True,
                      default=None)
    photo_url =Column(String(2048),
                      nullable=True,
                      default=None,
                      unique=True)
    
    threads = relationship(
        "Thread",
        back_populates="insta_user"
    )


class Account(Base):
    __tablename__ = 'accounts'
    __table_args__ = (
        # один профиль Vision — один аккаунт (NULL не мешает: аккаунтов без профиля может быть много)
        UniqueConstraint('folder_id', 'profile_id',
                         name='uq_accounts_folder_profile'),
    )
    
    id = Column(BigInteger,
                primary_key=True,
                index=True)
    insta_id = Column(String,
                      nullable=True,
                      default=None)
    full_name = Column(String,
                      nullable=True,
                      default=None)
    photo_url =Column(String(2048),
                      nullable=True,
                      default=None,
                      unique=True)
    username = Column(String,
                      nullable=False,
                      unique=True)
    view_name = Column(String,
                      nullable=True,
                      default=None)
    password = Column(String)
    utc = Column(String,
                 nullable=True,
                 default=None)
    # session = Column(JSONB,
    #                  nullable=True,
    #                  default=None)
    # is_active = Column(String,
    #                    default=SessionStatusEnum.INACTIVE)
    # has_error = Column(Boolean,
    #                   default=False,
    #                   server_default="false")
    created_at = Column(TIMESTAMP(timezone=True),
                        nullable=True,
                        default=None)
    updated_at = Column(TIMESTAMP(timezone=True), # время последнего polling`а
                        nullable=True,
                        default=None)
    # proxy_url = Column(String,
    #                   nullable=True,
    #                   default=None)
    is_active = Column(Boolean,
                      default=True,
                      server_default="true")
    is_hidden = Column(Boolean, default=False,
                        server_default='false')
    parse_whole_thread_list = Column(Boolean,
                                     default=False,
                                     nullable=False,
                                     server_default='false')
    last_comment_notification_at = Column(TIMESTAMP(timezone=True),  # время самого свежего обработанного коммента
                                          nullable=True,
                                          default=None)
    # периодичность фоновых опросов (start_polling_for_account_thread / ..._comments)
    # и когда задача ставилась последний раз
    threads_poll_interval = Column(Interval,
                                   nullable=False,
                                   default=timedelta(minutes=10),
                                   server_default=sa_text("interval '10 minutes'"))
    comments_poll_interval = Column(Interval,
                                    nullable=False,
                                    default=timedelta(minutes=15),
                                    server_default=sa_text("interval '15 minutes'"))
    threads_polled_at = Column(TIMESTAMP(timezone=True),
                               nullable=True,
                               default=None)
    comments_polled_at = Column(TIMESTAMP(timezone=True),
                                nullable=True,
                                default=None)
    # ai settings
    # ai_model_id = Column(Integer,
    #                      ForeignKey('ai_models.id'),
    #                      nullable=True,
    #                      default=None)
    folder_id = Column(String,
                      nullable=True,
                      default=None)
    profile_id = Column(String,
                        nullable=True,
                        default=None)
    information = Column(Text)
    #

    # ---------- админка ----------
    group_id = Column(BigInteger,
                      ForeignKey('account_groups.id',
                                 ondelete='SET NULL'),
                      nullable=True,
                      default=None,
                      index=True)

    # архив: бот не отвечает, аккаунт уходит из обзора; статистика остаётся
    archived_at = Column(TIMESTAMP(timezone=True),
                         nullable=True,
                         default=None,
                         index=True)
    # состояние подключения (точка в списке аккаунтов)
    status = Column(String(16),
                    nullable=False,
                    default=AccountStatusEnum.OK,
                    server_default=AccountStatusEnum.OK.value)

    group = relationship('AccountGroup',
                         back_populates='accounts')

    funnel = relationship('Funnel',
                          back_populates='account',
                          uselist=False,
                          cascade='all, delete-orphan')

    # opt_outs = relationship('AccountOptOut',
    #                         back_populates='account',
    #                         cascade='all, delete-orphan')
    # -----------------------------

    # ai_model = relationship('AIModel',
    #                         back_populates="accounts")
    
    threads = relationship(
        "Thread",
        back_populates="account",
        cascade="all, delete-orphan"
    )

    coffee_photos = relationship(
        "CoffeeScenarioPhoto",
        back_populates="account",
        cascade="all, delete-orphan"
    )

    comment_notifications = relationship(
        "CommentNotification",
        back_populates="account",
        cascade="all, delete-orphan",
    )


class CoffeeScenarioPhoto(Base):
    __tablename__ = "coffee_scenario_photos"

    id = Column(
        BigInteger,
        primary_key=True,
        index=True,
    )

    account_id = Column(
        BigInteger,
        ForeignKey("accounts.id",
        ondelete="SET NULL"),
        nullable=True,
        default=None,
    )

    media_url = Column(
        String(2048),
        nullable=False
    )

    purpose = Column(
        String(50),
        nullable=False
    )

    name = Column(
        String(2048),
        nullable=True,
        default=None,
    )

    description = Column(Text,
                         nullable=True,
                         default=None)

    account = relationship(
        "Account",
        back_populates="coffee_photos"
    )



class Admin(Base):
    __tablename__ = 'admins'
    
    id = Column(BigInteger,
                primary_key=True,
                index=True)
    username = Column(String,
                      nullable=False,
                      unique=True)
    password = Column(String)
    refresh_token = Column(String,
                           nullable=True)
    # права админа. Источник истины — БД, а не claims в токене:
    # так отзыв права срабатывает сразу, а не после истечения access-токена.
    is_superadmin = Column(Boolean,
                           nullable=False,
                           default=False,
                           server_default='false')
    scopes = Column(ARRAY(String),
                    nullable=False,
                    default=list,
                    server_default='{}')



# class AIModel(Base):
#     __tablename__ = 'ai_models'

#     id = Column(Integer,
#                 primary_key=True,
#                 index=True)
#     name = Column(String)

#     accounts = relationship('Account',
#                           back_populates="ai_model")


class Message(Base):
    __tablename__ = 'messages'
    
    id = Column(BigInteger,
                primary_key=True,
                index=True)
    #
    message_id = Column(String,
                  nullable=True,
                  default=None)
    created_at = Column(TIMESTAMP(timezone=True),
                        nullable=True,
                        default=None)
    updated_at = Column(TIMESTAMP(timezone=True),
                        nullable=True,
                        default=None)
    text = Column(Text,
                  nullable=True,
                  default=None)
    type = Column(String,
                  nullable=False,
                  default=MessageTypeEnum.TEXT,
                  server_default='text')
    sender = Column(String,
                    nullable=False)
    status = Column(String,
                    nullable=False,
                    default=MessageStatusEnum.PENDING)
    translated_text = Column(Text,
                  nullable=True,
                  default=None,
                  server_default=None)
    retry_send_count = Column(Integer,
                              default=0,
                              server_default='0')

    thread_id = Column(
        BigInteger,
        ForeignKey(
            "threads.id",
            ondelete="CASCADE",
        ),
        nullable=False
    )
    thread = relationship(
        "Thread",
        back_populates="messages",
        foreign_keys=[thread_id]
    )

    attachments = relationship(
        "Attachment",
        back_populates="message",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    # какой ключ сработал на это сообщение (None — ключа нет)
    keyword_id = Column(BigInteger,
                        ForeignKey('keywords.id',
                                   ondelete='SET NULL'),
                        nullable=True,
                        default=None,
                        index=True)
    processed_at = Column(TIMESTAMP(timezone=True),   # когда сообщение проверили на ключи
                          nullable=True,
                          default=None)

    keyword = relationship('Keyword')

    # сообщение бота в директ в ответ на комментарий (1:1 — у коммента один ответ в директ)
    comment_notification_id = Column(BigInteger,
                                     ForeignKey('comment_notifications.id',
                                                ondelete='SET NULL'),
                                     nullable=True,
                                     default=None,
                                     unique=True)

    comment_notification = relationship('CommentNotification',
                                        back_populates='dm_message')


class Attachment(Base):
    __tablename__ = 'attachments'

    # предполагаю только фото и видео (пока)
    
    id = Column(BigInteger,
                primary_key=True,
                index=True)
    media_type = Column(String)
    media_url = Column(String)

    message_id = Column(
        BigInteger,
        ForeignKey("messages.id",
                   ondelete="CASCADE"),
        nullable=False,
    )

    message = relationship(
        "Message",
        back_populates="attachments"
    )


class CommentNotification(Base):
    __tablename__ = 'comment_notifications'
    __table_args__ = (
        UniqueConstraint(
            'account_id',
            'comment_id',
            name='uq_comment_notifications_account_comment',
        ),
    )

    id = Column(BigInteger,
                primary_key=True,
                index=True)
    username = Column(String,
                      nullable=False)
    comment_id = Column(String,
                        nullable=False)
    media_pk = Column(String,
                        nullable=False)
    timestamp = Column(TIMESTAMP(timezone=True),
                       nullable=True,
                       default=None)
    shortcode = Column(String,
                      nullable=True)
    text = Column(String,
                  nullable=False)
    comment_answer = Column(Text,
                            nullable=True,
                            default=None,
                            server_default=None)
    dm_answer = Column(Text,
                       nullable=True,
                       default=None,
                       server_default=None)

    account_id = Column(
        BigInteger,
        ForeignKey(
            "accounts.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True
    )
    account = relationship(
        "Account",
        back_populates="comment_notifications",
        foreign_keys=[account_id]
    )

    # какой ключ сработал на этот коммент (None — ключа нет, коммент игнорируется)
    keyword_id = Column(BigInteger,
                        ForeignKey('keywords.id',
                                   ondelete='SET NULL'),
                        nullable=True,
                        default=None,
                        index=True)
    processed_at = Column(TIMESTAMP(timezone=True),   # когда коммент проверили на ключи
                          nullable=True,
                          default=None)

    keyword = relationship('Keyword')

    # ответ бота в директ (Message.comment_notification_id), None — ещё не написали
    dm_message = relationship('Message',
                              back_populates='comment_notification',
                              uselist=False,
                              passive_deletes=True)   # SET NULL делает сама БД


# ===================== админка автоответчика =====================

class AccountGroup(Base):
    """Группа аккаунтов одной тематики. Аккаунт состоит максимум в одной группе."""
    __tablename__ = 'account_groups'

    id = Column(BigInteger,
                primary_key=True,
                index=True)
    name = Column(String(255),
                  nullable=False,
                  unique=True)
    color = Column(String(16),            # '#8b7bff'
                   nullable=False,
                   default='#8b7bff',
                   server_default='#8b7bff')
    # source = Column(String(32),
    #                 nullable=False,
    #                 default=GroupSourceEnum.MANUAL,
    #                 server_default=GroupSourceEnum.MANUAL.value)
    # influa_cluster = Column(String(255),  # имя/ID кластера INFLUA, если source = influa_cluster
    #                         nullable=True,
    #                         default=None)
    created_at = Column(TIMESTAMP(timezone=True),
                        nullable=False,
                        server_default=func.now())

    accounts = relationship('Account',
                            back_populates='group')


def empty_replies():
    # {'variants': [{'id': 'a1b2c3d4', 'text': 'Sent it to your DMs 💌', 'sent': 0}, ...],
    #  'recent': [id последних N отправленных]} — см. utils/replies.py
    return {'variants': [], 'recent': []}


class Funnel(Base):
    """
    Воронка аккаунта (OneToOne с Account).
    Варианты ответов хранятся прямо здесь в JSONB:
        {'variants': [{'id', 'text', 'sent'}, ...], 'recent': [variant_id, ...]}
    sent — сколько раз отправлен вариант; recent — id последних N отправленных,
    чтобы не повторяться. Формат и работа с ним — utils/replies.py.
    """
    __tablename__ = 'funnels'

    id = Column(BigInteger,
                primary_key=True,
                index=True)
    account_id = Column(BigInteger,
                        ForeignKey('accounts.id',
                                   ondelete='CASCADE'),
                        nullable=False,
                        unique=True)
    is_active = Column(Boolean,
                       nullable=False,
                       default=True,
                       server_default='true')
    link = Column(String(2048),           # ссылка по умолчанию для {link}
                  nullable=True,
                  default=None)
    comment_replies = Column(JSONB,       # ответы под комментарием
                             nullable=False,
                             default=empty_replies,
                             server_default=sa_text("'{\"variants\": [], \"recent\": []}'::jsonb"))
    dm_replies = Column(JSONB,            # сообщения в директ после комментария с ключом
                        nullable=False,
                        default=empty_replies,
                        server_default=sa_text("'{\"variants\": [], \"recent\": []}'::jsonb"))
    # «Воронка директа»: человек написал в директ без ключа
    greeting_replies = Column(JSONB,      # приветствие с вопросом
                              nullable=False,
                              default=empty_replies,
                              server_default=sa_text("'{\"variants\": [], \"recent\": []}'::jsonb"))
    greeting_yes_replies = Column(JSONB,  # ответ, если на приветствие ответили «да»
                                  nullable=False,
                                  default=empty_replies,
                                  server_default=sa_text("'{\"variants\": [], \"recent\": []}'::jsonb"))
    greeting_no_replies = Column(JSONB,   # ответ, если ответили «нет»
                                 nullable=False,
                                 default=empty_replies,
                                 server_default=sa_text("'{\"variants\": [], \"recent\": []}'::jsonb"))
    created_at = Column(TIMESTAMP(timezone=True),
                        nullable=False,
                        server_default=func.now())
    updated_at = Column(TIMESTAMP(timezone=True),
                        nullable=True,
                        default=None,
                        onupdate=func.now())

    account = relationship('Account',
                           back_populates='funnel')
    keywords = relationship('Keyword',
                            back_populates='funnel',
                            cascade='all, delete-orphan',
                            order_by='Keyword.id',
                            lazy='selectin')


class Keyword(Base):
    """
    Ключ воронки. Переиспользование = копия записи с другим funnel_id
    (copied_from_id помнит, откуда скопировали).
    """
    __tablename__ = 'keywords'
    __table_args__ = (
        UniqueConstraint('funnel_id', 'name',
                         name='uq_keywords_funnel_name'),
    )

    id = Column(BigInteger,
                primary_key=True,
                index=True)
    funnel_id = Column(BigInteger,
                       ForeignKey('funnels.id',
                                  ondelete='CASCADE'),
                       nullable=False,
                       index=True)
    name = Column(String(255),            # KNEES
                  nullable=False)
    description = Column(String(255),     # продукт: гайд «Колени без таблеток»
                         nullable=True,
                         default=None)
    triggers = Column(ARRAY(String),      # ['KNEES', 'knee', 'колени']
                      nullable=False,
                      default=list,
                      server_default='{}')
    match_mode = Column(String(16),       # KeywordMatchEnum: exact / contains / fuzzy
                        nullable=False,
                        default=KeywordMatchEnum.CONTAINS,
                        server_default=KeywordMatchEnum.CONTAINS.value)
    link = Column(String(2048),           # своя ссылка ключа; None — берётся funnel.link
                  nullable=True,
                  default=None)
    is_active = Column(Boolean,
                       nullable=False,
                       default=True,
                       server_default='true')
    copied_from_id = Column(BigInteger,
                            ForeignKey('keywords.id',
                                       ondelete='SET NULL'),
                            nullable=True,
                            default=None)
    created_at = Column(TIMESTAMP(timezone=True),
                        nullable=False,
                        server_default=func.now())

    funnel = relationship('Funnel',
                          back_populates='keywords')


class Event(Base):
    """
    Журнал: каждое входящее, отправка и отказ.
    Источник статистики (обзор, по дням, по ключам) и экрана «Журнал».
    """
    __tablename__ = 'events'
    __table_args__ = (
        Index('ix_events_account_created', 'account_id', 'created_at'),
        Index('ix_events_keyword_created', 'keyword_id', 'created_at'),
    )

    id = Column(BigInteger,
                primary_key=True,
                index=True)
    created_at = Column(TIMESTAMP(timezone=True),
                        nullable=False,
                        server_default=func.now())
    type = Column(String(32),             # EventTypeEnum
                  nullable=False)
    level = Column(String(16),            # EventLevelEnum
                   nullable=False,
                   default=EventLevelEnum.INFO,
                   server_default=EventLevelEnum.INFO.value)
    error_code = Column(String(32),       # EventErrorCodeEnum, для группировки ошибок
                        nullable=True,
                        default=None)
    account_id = Column(BigInteger,
                        ForeignKey('accounts.id',
                                   ondelete='CASCADE'),
                        nullable=False)
    keyword_id = Column(BigInteger,
                        ForeignKey('keywords.id',
                                   ondelete='SET NULL'),
                        nullable=True,
                        default=None)
    username = Column(String,             # собеседник
                      nullable=True,
                      default=None)
    text = Column(Text,                   # отправленный/полученный текст
                  nullable=True,
                  default=None)
    details = Column(Text,                # «у человека закрыты сообщения»
                     nullable=True,
                     default=None)

    account = relationship('Account')
    keyword = relationship('Keyword')


class Thread(Base):
    __tablename__ = 'threads'

    id = Column(Integer,
                primary_key=True,
                index=True)
    thread_id = Column(Text)
    timestamp_last_seen_message = Column(TIMESTAMP(timezone=True),
                                         nullable=True,
                                         default=None)
    # last_message_id = Column(Text)
    last_message_id = Column(Integer,
                             default=0,
                             server_default='0')
    context = Column(Text)
    account_id = Column(
        BigInteger,
        ForeignKey("accounts.id",
        ondelete="SET NULL"),
        nullable=True,
        default=None,
    )
    is_approved = Column(Boolean, default=False)
    is_blocked = Column(Boolean, default=False,
                        server_default='false')
    proccess_block = Column(Boolean, default=False,
                        server_default='false')
    # is_spam = Column(Boolean, default=False)
    insta_user_id = Column(
        BigInteger,
        ForeignKey("users.id",
        ondelete="SET NULL"),
        nullable=True,
        default=None,
    )
    notes = Column(Text)
    is_unread = Column(Boolean,
                       default=True)
    is_pinned = Column(Boolean,
                       default=False,
                       server_default='false')
    user_information = Column(JSONB,
                              nullable=True,
                              default=None)
    original_user_information = Column(JSONB,
                                       nullable=True,
                                       default=None)
    color_level = Column(String,
                         nullable=False,
                         default=ThreadColorEnum.GREY)
    ai_model = Column(String,
                      nullable=False,
                      default=AIModelEnum.CLAUDE_SONNET_5,
                      server_default='anthropic/claude-sonnet-5')
    ai_temperature = Column(Float,
                            default=0.5,
                            server_default='0.5')
    language = Column(String,
                      nullable=False,
                      default=LanguageEnum.ENGLISH,
                      server_default='English')

    coffee_state = Column(JSONB,
                          nullable=True,
                          default=None)
    # воронка директа: состояние треда (ThreadFunnelStateEnum) и когда оно сменилось.
    # Меняется только через utils.funnel_state.set_thread_funnel_state (атомарно)
    funnel_state = Column(String(32),
                          nullable=False,
                          default=ThreadFunnelStateEnum.NEW.value,
                          server_default=ThreadFunnelStateEnum.NEW.value)
    funnel_state_at = Column(TIMESTAMP(timezone=True),
                             nullable=True,
                             default=None)

    
    account = relationship("Account", back_populates="threads")
    insta_user = relationship("InstaUser", back_populates="threads")

    messages = relationship(
        "Message",
        back_populates="thread",
        cascade="all, delete-orphan"
    )



engine = create_async_engine(
    db_url,
    pool_size=10,          # число постоянных соединений в пуле
    max_overflow=20,       # доп. соединения при пиках нагрузки
    pool_timeout=30,       # таймаут ожидания соединения
    echo=False,            # можно поставить True для логов SQL
)

# Асинхронная сессия
session = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

# Рефлексия схемы (требует отдельного подключения)
# async def init_models():
#     async with engine.begin() as conn:
#         await conn.run_sync(lambda sync_conn: Base.prepare(autoload_with=sync_conn))
#     print("✅ Database schema reflected successfully.")


async def init_models():
    async with engine.begin() as conn:
        # Создаем таблицы
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    print("✅ Database schema created successfully.")


# Пример получения сессии
async def get_session():
    async with session() as _session:
        yield _session
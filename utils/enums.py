from enum import Enum


# class MessageTypeEnum(str, Enum):
#     TEXT = "text"
#     VIDEO = "video"
#     PHOTO = "photo"
#     AUDIO = "audio"
#     AUDIOMESSAGE = "audiomessage"
#     VIDEOMESSAGE = "videomessage"


class MessageTypeEnum(str, Enum):
    # without attachments
    TEXT = "text"
    SYSTEM = 'system'
    REACTION = 'reaction'
    UNDEFINED = 'undefined'

    # with attachments
    SHARED = 'shared'
    PHOTO = "photo"
    VIDEO = "video"
    AUDIO = "audio"
    MUTLI_MEDIA = 'multi_media'


class MessageStatusEnum(str, Enum):
    APPROVED = "approved"
    MODERATED = "moderated"
    PENDING = "pending"
    REJECTED = 'rejected'



class SessionStatusEnum(str, Enum):
    ACTIVE = 'active'
    PROCESS = 'process'
    INACTIVE = 'inactive'


class ThreadColorEnum(str, Enum):
    GREEN = "green"
    YELLOW = "yellow"
    RED = "red"
    DARK_RED = 'dark_red'
    GREY = "grey"


class AIModelEnum(str, Enum):
    CLAUDE_SONNET_5 = 'anthropic/claude-sonnet-5'
    CLAUDE_SONNET_4_6 = 'anthropic/claude-sonnet-4.6'
    CLAUDE_SONNET_4_5 = 'anthropic/claude-sonnet-4.5'
    CLAUDE_OPUS_4_8 = 'anthropic/claude-opus-4.8'
    CLAUDE_OPUS_4_6 = 'anthropic/claude-opus-4.6'
    DEEPSEEK_LATEST = "deepseek/deepseek-v4.1-flash"
    QWEN_3 = 'qwen/qwen3-14b'
    QWEN_ORCA = 'obsidian/Qwen3.8-27B'
    GLM_FREE = 'z-ai/glm-5.2:free'
    GLM_4_6 = 'z-ai/glm-4.6'


class LanguageEnum(str, Enum):
    AFRIKAANS = "Afrikaans"
    ARABIC = "Arabic"
    BENGALI = "Bengali"
    BULGARIAN = "Bulgarian"
    CANTONESE = "Cantonese"
    CHINESE = "Chinese"
    CROATIAN = "Croatian"
    CZECH = "Czech"
    DANISH = "Danish"
    DUTCH = "Dutch"
    ENGLISH = "English"
    FINNISH = "Finnish"
    FILIPINO = "Filipino"
    FRENCH = "French"
    GERMAN = "German"
    GREEK = "Greek"
    GUJARATI = "Gujarati"
    HEBREW = "Hebrew"
    HINDI = "Hindi"
    HUNGARIAN = "Hungarian"
    INDONESIAN = "Indonesian"
    ITALIAN = "Italian"
    JAPANESE = "Japanese"
    KANNADA = "Kannada"
    KOREAN = "Korean"
    MALAY = "Malay"
    MALAYALAM = "Malayalam"
    MARATHI = "Marathi"
    NIGERIAN_PIDGIN = "Nigerian Pidgin"
    NORWEGIAN = "Norwegian"
    ODIA = "Odia"
    PERSIAN = "Persian"
    POLISH = "Polish"
    PORTUGUESE = "Portuguese"
    PUNJABI = "Punjabi"
    ROMANIAN = "Romanian"
    RUSSIAN = "Russian"
    SERBIAN = "Serbian"
    SLOVAK = "Slovak"
    SPANISH = "Spanish"
    SWAHILI = "Swahili"
    SWEDISH = "Swedish"
    TAMIL = "Tamil"
    TELUGU = "Telugu"
    THAI = "Thai"
    TURKISH = "Turkish"
    UKRAINIAN = "Ukrainian"
    URDU = "Urdu"
    VIETNAMESE = "Vietnamese"
    ZULU = "Zulu"


class ScenarioStatus(str, Enum):
    ACTIVE = "active"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class ScenarioEvaluationType(str, Enum):
    NOAL = "noal"
    CHOICE = "choice"
    SCORE = 'score'

class ScenarioConditionOperator(str, Enum):
    # AI отдаёт вероятности числами — сравниваем только численно
    GREATER = "gt"
    GREATER_OR_EQUAL = "gte"
    LESS = "lt"
    LESS_OR_EQUAL = "lte"


class CoffeeStatusEnum(str, Enum):
    ACTIVE = "active"
    MODERATING = 'moderating'
    PAUSE = 'in pause'
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    PREPARING = 'preparing'


class CoffeeStepLogSchema(str, Enum):
    WAITING = 'waiting'
    COMPLETED = 'completed'
    CANCELLED = "cancelled"


class CoffeeStepTypeSchema(str, Enum):
    TEXT_MESSAGE = 'text'
    PHOTO_MESSAGE = 'photo'
    MODERATING = 'moderating'
    PREPARING = 'preparing'
    

# ===================== админка автоответчика =====================

class GroupSourceEnum(str, Enum):
    MANUAL = 'manual'                  # аккаунты добавляют руками
    INFLUA_CLUSTER = 'influa_cluster'  # аккаунты блогеров кластера INFLUA попадают сами


class GroupColorEnum(str, Enum):
    """Палитра групп — те же 8 цветов, что в редакторе группы на фронте."""
    VIOLET = '#8b7bff'
    GREEN = '#3ddc97'
    YELLOW = '#f2b84b'
    BLUE = '#5aa2ff'
    RED = '#ff5d6c'
    PINK = '#e07bff'
    CYAN = '#7ee8fa'
    LIME = '#b8f2a0'


class AccountStatusEnum(str, Enum):
    OK = 'ok'            # работает
    WARNING = 'warning'  # скоро сломается: проблемы с сессией или прокси
    ERROR = 'error'      # не работает
    DISABLE = 'disable'  # выключен вручную (accounts.is_active = false) — это не проблема


# статусы, которые не считаются проблемой (problems_count)
ACCOUNT_NOT_PROBLEM_STATUSES = (AccountStatusEnum.OK.value, AccountStatusEnum.DISABLE.value)


class ThreadFunnelStateEnum(str, Enum):
    """Где тред в воронке директа (threads.funnel_state). Хранится строкой, не PG ENUM."""
    NEW = 'new'                      # бот в треде ещё ничего не делал
    GREETING_SENT = 'greeting_sent'  # приветствие с вопросом ушло, ждём ответа
    GUIDE_SENT = 'guide_sent'        # ссылка выдана: «да» на приветствие или ответ на коммент с ключом
    DECLINED = 'declined'            # ответили «нет», бот ответил и больше не пишет
    HUMAN = 'human'                  # в переписку вмешался человек — бот молчит
    SKIPPED = 'skipped'              # бот не участвует: старая переписка, стоп-слово и т. п.


class DmActionEnum(str, Enum):
    """Что бот делает в ответ на реплику человека в директе (try_answer_by_message)."""
    KEYWORD_REPLY = 'keyword_reply'   # dm_replies + ссылка ключа → guide_sent
    GREETING = 'greeting'             # greeting_replies → greeting_sent
    GREETING_YES = 'greeting_yes'     # greeting_yes_replies + ссылка воронки → guide_sent (нейронка, позже)
    GREETING_NO = 'greeting_no'       # greeting_no_replies → declined (нейронка, позже)


class KeywordMatchEnum(str, Enum):
    EXACT = 'exact'        # точное
    CONTAINS = 'contains'  # содержит
    FUZZY = 'fuzzy'        # + опечатки


class EventTypeEnum(str, Enum):
    # входящие
    KEYWORD_COMMENT = 'keyword_comment'  # ключ в комментарии
    KEYWORD_DM = 'keyword_dm'            # ключ сразу в директ
    DM_NO_KEYWORD = 'dm_no_keyword'      # сообщение в директ без ключа
    USER_REPLIED = 'user_replied'        # ответил боту в директе
    # исходящие
    COMMENT_REPLY_SENT = 'comment_reply_sent'
    DM_SENT = 'dm_sent'
    LINK_SENT = 'link_sent'              # бот выдал ссылку (последний шаг воронки)
    # проблемы
    NOT_DELIVERED = 'not_delivered'      # не доставлено (error_code — причина)
    ACCOUNT_ISSUE = 'account_issue'      # проблема аккаунта: сессия, прокси, лимит


class EventLevelEnum(str, Enum):
    INFO = 'info'
    WARNING = 'warning'
    ERROR = 'error'


class EventErrorCodeEnum(str, Enum):
    DM_CLOSED = 'dm_closed'            # у человека закрыты сообщения
    RATE_LIMIT = 'rate_limit'          # лимит / action block
    LINK_BROKEN = 'link_broken'        # ссылка не открывается
    SESSION_EXPIRED = 'session_expired'
    PROXY = 'proxy'
    BROWSER = 'browser'                # не удалось подключиться к профилю
    UNKNOWN = 'unknown'

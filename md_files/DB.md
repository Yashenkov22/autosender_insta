# База данных автоответчика

Описание схемы PostgreSQL для фронта админ-панели. Фронт работает только через API, но поля в ответах API в основном повторяют поля таблиц, поэтому названия и значения ниже — те же, что придут в JSON.

Источник истины — модели в `db/base.py` и перечисления в `utils/enums.py`.

## Общие правила

- Все даты — `timestamptz`, в API приходят в ISO 8601 с часовым поясом (`2026-11-25T13:09:29.262484Z`).
- `id` — целые числа (`bigint`). Некоторые старые ручки отдают `id` аккаунта строкой — смотри конкретную ручку.
- Перечисления хранятся строками (`varchar`), не типом enum в Postgres. Списки значений — в разделе «Перечисления».
- Массивы (`varchar[]`) приходят как JSON-массивы строк.

## Схема связей

```
account_groups 1 ──── * accounts 1 ──── 1 funnels 1 ──── * keywords
                            │                                  │
                            ├── * comment_notifications ───────┤ (keyword_id)
                            ├── * events ──────────────────────┤ (keyword_id)
                            └── * threads 1 ── * messages ─────┘ (keyword_id)
                                     │             └── * attachments
                                     └── users (собеседник)
```

- Аккаунт состоит максимум в одной группе (`accounts.group_id`, может быть `NULL` — «Без группы»).
- У аккаунта ровно одна воронка (`funnels.account_id` уникален). Она создаётся автоматически вместе с аккаунтом.
- У воронки много ключей. Ключ можно скопировать в другую воронку — это новая запись с `copied_from_id`.
- Комментарий, сообщение в директ и событие журнала могут ссылаться на ключ, который в них сработал.
- У комментария может быть один ответ бота в директ: `messages.comment_notification_id` (1:1). Через это сообщение видна вся переписка, которая началась с комментария.

---

## Таблицы админки

### `account_groups` — группы аккаунтов

Экран «Группы», переключатель групп на «Обзоре».

| Поле | Тип | Null | По умолчанию | Описание |
|---|---|---|---|---|
| `id` | bigint | нет | авто | |
| `name` | varchar(255) | нет | | Название, уникально. API проверяет уникальность без учёта регистра |
| `color` | varchar(16) | нет | `#8b7bff` | Цвет точки группы, только из `GroupColorEnum` (ручки другие цвета не принимают) |
| `created_at` | timestamptz | нет | `now()` | |

Удаление группы не удаляет аккаунты: у них `group_id` становится `NULL`.

### `accounts` — Instagram-аккаунты

Экран «Аккаунты», строки таблицы «Обзора». Подключение к Instagram идёт через браузерный профиль Vision (playwright), не через Meta API.

| Поле | Тип | Null | По умолчанию | Описание |
|---|---|---|---|---|
| `id` | bigint | нет | авто | |
| `username` | varchar | нет | | Ник в Instagram без `@`, в нижнем регистре, уникален |
| `view_name` | varchar | да | | Отображаемое имя в админке. Если пусто — показывать `username` |
| `full_name` | varchar | да | | Имя из профиля Instagram |
| `insta_id` | varchar | да | | ID аккаунта в Instagram |
| `photo_url` | varchar(2048) | да | | Аватар |
| `password` | varchar | да | | Зашифрованный пароль. Фронту не отдаётся |
| `utc` | varchar | да | | Часовой пояс аккаунта, ключ вида `Europe/Moscow` |
| `group_id` | bigint | да | | → `account_groups.id`. `NULL` — «Без группы» |
| `status` | varchar(16) | нет | `ok` | Состояние подключения: `ok` / `warning` / `error` / `disable` (точка в списке аккаунтов) |
| `archived_at` | timestamptz | да | | Дата архивации. `NULL` — аккаунт активен. Архивный аккаунт не отвечает и не попадает в «Обзор» без переключателя «+ архив», но его статистика сохраняется |
| `is_active` | boolean | да | | Старый флаг: включён ли опрос аккаунта воркерами (переписки, отправка). Это **не** тумблер «бот отвечает» — тот в `funnels.is_active`. Меняется через `PATCH /api/accounts/{id}` |
| `is_hidden` | boolean | да | `false` | Старый флаг «скрыт из списка» |
| `folder_id` | varchar | да | | Папка профиля Vision |
| `profile_id` | varchar | да | | Профиль Vision. Пара `folder_id` + `profile_id` уникальна (`uq_accounts_folder_profile`) |
| `parse_whole_thread_list` | boolean | нет | `false` | Служебный флаг парсера чатов |
| `last_comment_notification_at` | timestamptz | да | | Время самого свежего обработанного комментария |
| `threads_poll_interval` | interval | нет | `10 minutes` | Как часто ставить парсинг чатов (`start_polling_for_account_thread`) |
| `comments_poll_interval` | interval | нет | `15 minutes` | Как часто ставить парсинг комментариев (`start_polling_for_account_comments`) |
| `threads_polled_at` | timestamptz | да | | Когда последний раз ставилась задача `parse_account`. `NULL` — ещё не ставилась, аккаунт опрашивается на ближайшем тике |
| `comments_polled_at` | timestamptz | да | | Когда последний раз ставилась задача `try_check_comments` |
| `information` | text | да | | Свободное описание аккаунта |
| `created_at` | timestamptz | да | | |
| `updated_at` | timestamptz | да | | Время последнего опроса аккаунта парсером |

### `funnels` — воронка аккаунта

Вкладка «Ключи» у аккаунта. Одна на аккаунт.

| Поле | Тип | Null | По умолчанию | Описание |
|---|---|---|---|---|
| `id` | bigint | нет | авто | |
| `account_id` | bigint | нет | | → `accounts.id`, уникален (1:1). Удаляется вместе с аккаунтом |
| `is_active` | boolean | нет | `true` | Тумблер «бот отвечает». Выключенная воронка не реагирует ни на один ключ |
| `link` | varchar(2048) | да | | Ссылка по умолчанию для `{link}` в ответах |
| `comment_replies` | jsonb | нет | `{"variants": [], "recent": []}` | Ответы под комментарием (см. ниже) |
| `dm_replies` | jsonb | нет | `{"variants": [], "recent": []}` | Сообщения в директ после комментария с ключом (см. ниже) |
| `greeting_replies` | jsonb | нет | `{"variants": [], "recent": []}` | «Воронка директа»: приветствие с вопросом. Уходит, если человек написал в директ без ключа |
| `greeting_yes_replies` | jsonb | нет | `{"variants": [], "recent": []}` | «Воронка директа»: ответ, если на приветствие ответили «да» |
| `greeting_no_replies` | jsonb | нет | `{"variants": [], "recent": []}` | «Воронка директа»: ответ, если ответили «нет» |
| `created_at` | timestamptz | нет | `now()` | |
| `updated_at` | timestamptz | да | | Обновляется при изменении |

Формат всех пяти колонок с вариантами (`comment_replies`, `dm_replies`, `greeting_replies`, `greeting_yes_replies`, `greeting_no_replies`), с миграции `0005`:

```json
{
  "variants": [
    {"id": "a1b2c3d4", "text": "Sent it to your DMs 💌", "sent": 124},
    {"id": "9f8e7d6c", "text": "Done! Check your messages, {username}", "sent": 61}
  ],
  "recent": ["9f8e7d6c", "a1b2c3d4"]
}
```

- `variants` — варианты ответа в порядке добавления (A, B, C…). `id` не меняется при правке текста, `sent` — сколько раз бот отправил вариант. Правка текста обнуляет `sent`.
- `recent` — `id` последних 3 отправленных, свежие первыми. Заполняет бот, чтобы не повторяться: пока есть другие варианты, недавние не берутся.
- Подстановки в тексте: `{username}` (ник комментатора) и `{link}` (ссылка ключа, если её нет — ссылка воронки). Другие подстановки ручки не принимают. Если ссылки нет ни у ключа, ни у воронки, варианты с `{link}` пропускаются.
- Вариантов не больше 20. Текст: под комментарием до 2200 символов, во всех остальных блоках (это сообщения в директ) до 1000.
- Вариантов нет — бот пока отправляет заглушки `test_reply` / `test_dm`, как раньше.

### `keywords` — ключи воронки

Список ключей слева на вкладке «Ключи».

| Поле | Тип | Null | По умолчанию | Описание |
|---|---|---|---|---|
| `id` | bigint | нет | авто | |
| `funnel_id` | bigint | нет | | → `funnels.id`. Удаляется вместе с воронкой |
| `name` | varchar(255) | нет | | Название ключа (`KNEES`). Уникально внутри воронки |
| `description` | varchar(255) | да | | Продукт ключа: «гайд „Колени без таблеток“» |
| `triggers` | varchar[] | нет | `{}` | Слова, на которые срабатывает ключ: `["KNEES", "knee", "колени"]` |
| `match_mode` | varchar(16) | нет | `contains` | Как искать триггеры: `exact` / `contains` / `fuzzy` |
| `link` | varchar(2048) | да | | Своя ссылка ключа. `NULL` — берётся `funnels.link` |
| `is_active` | boolean | нет | `true` | Тумблер ключа |
| `copied_from_id` | bigint | да | | → `keywords.id`, откуда скопирован ключ |
| `created_at` | timestamptz | нет | `now()` | |

Как работает `match_mode`:

| Значение | На экране | Срабатывает |
|---|---|---|
| `exact` | точное | Весь текст целиком равен триггеру (регистр и пробелы по краям не важны). `test me` при триггере `test` — не сработает |
| `contains` | содержит | Триггер встречается в тексте как отдельное слово или фраза. Эмодзи, `#`, пунктуация вокруг не мешают: `#KNEES!!` → сработает, `kneecap` → нет |
| `fuzzy` | + опечатки | Как `contains` плюс опечатка в одну букву для триггеров из одного слова от 4 букв: `kness`, `knes` → сработает |

Если текст подходит под несколько ключей, выигрывает `exact`, затем ключ с меньшим `id`.

### `events` — журнал и статистика

Экран «Журнал» и все цифры на «Обзоре» и в статистике аккаунта считаются из этой таблицы. Фронт её только читает.

| Поле | Тип | Null | По умолчанию | Описание |
|---|---|---|---|---|
| `id` | bigint | нет | авто | |
| `created_at` | timestamptz | нет | `now()` | Время события (для комментария — время самого комментария) |
| `type` | varchar(32) | нет | | Что произошло, см. `EventTypeEnum` |
| `level` | varchar(16) | нет | `info` | `info` / `warning` / `error` |
| `error_code` | varchar(32) | да | | Причина ошибки, см. `EventErrorCodeEnum`. По нему журнал группирует одинаковые ошибки |
| `account_id` | bigint | нет | | → `accounts.id` |
| `keyword_id` | bigint | да | | → `keywords.id`, если событие связано с ключом |
| `username` | varchar | да | | Собеседник |
| `text` | text | да | | Полученный или отправленный текст |
| `details` | text | да | | Подробности для журнала: «у человека закрыты сообщения» |

Как метрики «Обзора» считаются из `type`:

| Метрика в API | Колонка на экране | `type` |
|---|---|---|
| `keys_comment` | ключей в комментах | `keyword_comment` |
| `keys_dm` | ключей в директ | `keyword_dm` |
| `no_keyword` | без ключа | `dm_no_keyword` |
| `comment_replies_sent` | ответ под комментом | `comment_reply_sent` |
| `replies_sent` | ответов отправлено | `dm_sent` |
| `user_replied` | ответили | `user_replied` |
| `not_delivered` | не доставлено | `not_delivered` |
| `links_sent` | получили ссылку | `link_sent` |

### `comment_notifications` — комментарии с ключом

Парсер сохраняет только комментарии, в которых нашёлся ключ воронки.

| Поле | Тип | Null | Описание |
|---|---|---|---|
| `id` | bigint | нет | |
| `account_id` | bigint | нет | → `accounts.id` |
| `keyword_id` | bigint | да | → `keywords.id`, какой ключ сработал |
| `comment_id` | varchar | нет | ID комментария в Instagram. Пара `account_id` + `comment_id` уникальна |
| `username` | varchar | нет | Автор комментария |
| `text` | varchar | нет | Текст комментария |
| `media_pk` | varchar | нет | ID поста |
| `shortcode` | varchar | да | Код поста для ссылки `instagram.com/p/{shortcode}` |
| `timestamp` | timestamptz | да | Время комментария |
| `processed_at` | timestamptz | да | Когда комментарий проверили на ключи |
| `comment_answer` | text | да | Что бот ответил под комментарием. `NULL` — ещё не ответил |
| `dm_answer` | text | да | Текст, который бот написал в директ. `NULL` — ещё не написал. Само сообщение и переписка — через `messages.comment_notification_id` |

---

## Таблицы чатов (из прошлой версии проекта)

Используются разделом переписок. Для админки автоответчика важны только поля, связанные с ключами.

### `threads` — переписки в директе

Основные поля: `id`, `account_id` (→ `accounts`), `insta_user_id` (→ `users`, собеседник), `thread_id` (ID переписки в Instagram), `is_unread`, `is_pinned`, `is_blocked`, `color_level` (`green` / `yellow` / `red` / `dark_red` / `grey`), `notes`, `language`, `user_information` (jsonb). Остальные поля — служебные для AI-ответов.

Воронка директа (миграция `0007`):

| Поле | Тип | Null | По умолчанию | Описание |
|---|---|---|---|---|
| `funnel_state` | varchar(32) | нет | `new` | Где тред в воронке директа, `ThreadFunnelStateEnum` (см. «Перечисления»). Треды, которые уже были до миграции, получили `skipped` |
| `funnel_state_at` | timestamptz | да | | Когда состояние сменилось последний раз. Нужно для «напоминания через N часов» |

### `messages` — сообщения переписки

| Поле | Тип | Null | Описание |
|---|---|---|---|
| `id` | bigint | нет | |
| `thread_id` | bigint | нет | → `threads.id` |
| `message_id` | varchar | да | ID сообщения в Instagram |
| `text` | text | да | |
| `type` | varchar | нет | `text` / `system` / `reaction` / `undefined` / `shared` / `photo` / `video` / `audio` / `multi_media` |
| `sender` | varchar | нет | Кто написал |
| `status` | varchar | нет | `approved` / `moderated` / `pending` / `rejected` |
| `keyword_id` | bigint | да | → `keywords.id`, какой ключ сработал в сообщении. Проставляет парсер чатов для новых сообщений человека (текст и подпись репоста), если воронка аккаунта включена |
| `processed_at` | timestamptz | да | Когда сообщение проверили на ключи |
| `comment_notification_id` | bigint | да | → `comment_notifications.id`, уникален. Заполнен, если это ответ бота в директ на комментарий. При удалении комментария становится `NULL` |
| `created_at`, `updated_at` | timestamptz | да | |

### `attachments` — вложения сообщений

`id`, `message_id` (→ `messages`), `media_type`, `media_url`.

### `users` — собеседники в Instagram

`id`, `insta_id`, `username`, `full_name`, `photo_url`.

### `admins` — админы панели

`id`, `username`, `is_superadmin`, `scopes` (массив прав, например `accounts:read`). Пароль и refresh-токен фронту не отдаются. Какие разделы рисовать, фронт берёт из `features` в ответе `/api/auth/me`.

### `coffee_scenario_photos`

Фото для старого сценария «кофе». К админке автоответчика не относится.

---

## Перечисления

### `account_groups.color` — `GroupColorEnum`

Палитра из 8 цветов, как в редакторе группы: `#8b7bff`, `#3ddc97`, `#f2b84b`, `#5aa2ff`, `#ff5d6c`, `#e07bff`, `#7ee8fa`, `#b8f2a0`. Хранится в нижнем регистре.

### `accounts.status` — `AccountStatusEnum`

| Значение | Значение на экране |
|---|---|
| `ok` | работает (зелёная точка) |
| `warning` | скоро сломается: проблемы с сессией или прокси (жёлтая) |
| `error` | не работает (красная) |
| `disable` | выключен вручную, `is_active = false` (пустой контур). Проблемой не считается |

Смена `is_active` через API меняет и статус: `false` → `disable`, `true` → `ok` (прежние `warning` / `error` затираются). `warning` и `error` пока никто не ставит: воркеры `accounts.status` не пишут. `GET /api/overview` отдаёт этот же статус. Архивация статус не меняет.

Архивный аккаунт определяется не статусом, а `archived_at IS NOT NULL` (серая точка).

### `keywords.match_mode` — `KeywordMatchEnum`

`exact` · `contains` · `fuzzy` — см. описание таблицы `keywords`.

### `events.type` — `EventTypeEnum`

| Значение | Что произошло |
|---|---|
| `keyword_comment` | человек написал ключ в комментарии |
| `keyword_dm` | человек написал ключ сразу в директ (пишет парсер чатов, по одному событию на сообщение) |
| `dm_no_keyword` | сообщение человека в директ без ключа (реакции, медиа без текста и сообщения со стороны аккаунта не считаются) |
| `user_replied` | человек ответил боту в директе |
| `comment_reply_sent` | бот ответил под комментарием |
| `dm_sent` | бот отправил сообщение в директ |
| `link_sent` | бот выдал ссылку (последний шаг воронки) |
| `not_delivered` | не удалось доставить (причина в `error_code`) |
| `account_issue` | проблема аккаунта: сессия, прокси, лимит |

### `events.level` — `EventLevelEnum`

`info` · `warning` · `error`

### `threads.funnel_state` — `ThreadFunnelStateEnum`

| Значение | Смысл |
|---|---|
| `new` | Бот в треде ещё ничего не делал |
| `greeting_sent` | Приветствие с вопросом ушло, ждём ответа. Ответ ни «да», ни «нет» — бот молчит, тред остаётся здесь |
| `guide_sent` | Ссылка выдана: после «да» на приветствие или после ответа в директ на комментарий с ключом |
| `declined` | Ответили «нет», бот ответил и больше не пишет |
| `human` | В переписку вмешался человек, бот молчит |
| `skipped` | Бот не участвует: старая переписка, стоп-слово и т. п. |

Хранится строкой, а не PG `ENUM`: новые значения добавляются без миграции типа.

### `events.error_code` — `EventErrorCodeEnum`

| Значение | Бейдж в журнале |
|---|---|
| `dm_closed` | у человека закрыты сообщения |
| `rate_limit` | лимит / action block |
| `link_broken` | ссылка не открывается |
| `session_expired` | сессия истекла |
| `proxy` | проблема с прокси |
| `browser` | не удалось подключиться к профилю браузера |
| `unknown` | неизвестная ошибка |

---

## Ручки, которые уже есть

Слова ключа (`triggers`) бэкенд чистит сам: обрезает пробелы, убирает пустые и дубли без учёта регистра (`ё` = `е`), первое написание остаётся.


| Метод и путь | Что делает |
|---|---|
| `GET /api/overview` | Экран «Обзор»: KPI, таблица групп или аккаунтов, сравнение с прошлым периодом. Параметры: `group_id` (`all` / id / `none`), `period` (`today` / `7d` / `30d` / `custom`), `date_from`, `date_to`, `tz`, `include_archived` |
| `GET /api/overview/groups` | Меню выбора группы с числом аккаунтов. Параметр `include_archived` |
| `GET /api/accounts` | Вкладка «Аккаунты»: все аккаунты (архивные тоже), по `username`, с `is_active`, `bot_active` и `keys_7d`. Параметр `tz` |
| `GET /api/accounts/{id}` | Подвкладка «Подключение»: строка списка `GET /api/accounts` плюс `created_at`, `folder_id`, `profile_id`, `threads_poll` и `comments_poll` (`{every, unit}`, `unit`: `minutes` / `hours` / `days`; интервал отдаётся в самой крупной единице, на которую делится нацело: 120 минут → `{every: 2, unit: "hours"}`), `threads_polled_at`, `comments_polled_at`. Параметр `tz`. `404` — аккаунта нет |
| `PATCH /api/accounts/{id}` | Правка карточки, только изменённые поля: `view_name` (`null` или пустая строка — сбросить), `group_id` (`null` — без группы), `folder_id` + `profile_id` (только парой), `threads_poll` / `comments_poll` (`{every, unit}`, `every` ≥ 1, `unit`: `minutes` / `hours` / `days`), `is_active` (bool, плановый опрос аккаунта; `null` — `400`; меняет и `status`: `true` → `ok`, `false` → `disable`). Ответ — карточка, как в `GET`. Ошибки: `404` группы нет, `409` профиль занят другим аккаунтом, `400` профиля нет в папке или пара неполная, неверная периодичность (`X-Error-Field: threads_poll` / `comments_poll`), `502` Vision недоступен. Заголовок `X-Error-Field` |
| `GET /api/accounts/{id}/stats` | Подвкладка «Статистика»: `totals`, `keys`, `daily`. Параметры как у `/api/overview`, кроме `group_id` и `include_archived` |
| `PATCH /api/accounts/{id}/archive` | «В архив» / «Вернуть»: `{archived: bool}`. Ответ — строка списка |
| `PATCH /api/accounts/{id}/bot` | Тумблер «бот отвечает»: `{active: bool}` → `funnels.is_active`. Ответ — строка списка |
| `GET /api/groups?tz=` | Таблица экрана «Группы», по порядку создания, без строки «Без группы»: `id`, `name`, `color`, `accounts_count` (активные), `archived_count`, `problems_count` (активные со `status NOT IN ('ok', 'disable')`), `keys_7d` (`keyword_comment` + `keyword_dm` за 7 суток в `tz` по активным) |
| `POST /api/groups` | Создать группу: `{name, color}`. `201` и строка таблицы. `409` — название занято (без учёта регистра), `400` — пустое название или цвет не из палитры. Только суперадмин |
| `PATCH /api/groups/{id}` | Название и/или цвет, только изменённое. Ответ — строка таблицы. Ошибки как у `POST`, `404` — группы нет. Только суперадмин |
| `DELETE /api/groups/{id}` | Удалить группу, `204`. Аккаунты остаются с `group_id = NULL`. `404` — группы нет. Только суперадмин |
| `POST /api/groups/{id}/accounts` | Добавить (перенести) аккаунты: `{account_ids: [...]}`. Всё или ничего: если какого-то аккаунта нет — `404` со списком id, ничего не меняется. Ответ — строка группы. Нужен `accounts:write` |
| `DELETE /api/groups/{id}/accounts/{account_id}` | Убрать аккаунт из группы (`group_id = NULL`). Если он не в этой группе — тоже `200`. Ответ — строка группы. Нужен `accounts:write` |
| `POST /api/account/create` | Создать аккаунт и пустую воронку: `{username, group_id?, folder_id?, profile_id?, view_name?, utc?}`. `201` и строка списка `GET /api/accounts`. Ошибки: `409` username или профиль заняты, `404` группы нет, `400` профиля нет в папке / неизвестный `utc`, `502` Vision недоступен. Заголовок `X-Error-Field` — какое поле подсветить |
| `GET /api/utils/folders` | Папки Vision. `502` — Vision недоступен |
| `GET /api/utils/folder_profiles?folder_id=` | Все профили папки с `is_taken` и `taken_by_username`. `502` — Vision недоступен |
| `GET /api/utils/utc_zones` | Часовые пояса: `[{value, label, offset}]`, `value` передаётся в `utc` |
| `GET /api/accounts/{id}/funnel` | Подвкладка «Ключи» одним запросом: воронка (`is_active`, `link`, `comment_replies`, `dm_replies`) и `keywords` по порядку создания. Воронки нет — создаётся пустая. `404` — аккаунта нет |
| `PATCH /api/accounts/{id}/funnel` | Ссылка воронки: `{link}`. `null` или пустая строка — убрать. Только `http(s)`, до 2048 символов, без пробелов, иначе `400` с `X-Error-Field: link`. Ответ — вся воронка, как в `GET`. `is_active` здесь не меняется — он в `PATCH /api/accounts/{id}/bot` |
| `POST /api/accounts/{id}/keywords` | Новый ключ: `{name, description?, triggers, match_mode}`. Пустые `triggers` → триггер = название. `201` и ключ. `409` — имя занято в воронке (без учёта регистра) |
| `POST /api/accounts/{id}/keywords/copy` | Копия ключа: `{source_keyword_id}`. Копируются `name`, `description`, `triggers`, `match_mode`; `link` пустой, ключ включён, `copied_from_id` = источник. `201`, `409` — имя занято, `404` — источника нет |
| `PATCH /api/keywords/{id}` | Только изменённые поля: `is_active`, `triggers`, `match_mode`, `link` (`null` — своей ссылки нет, берётся ссылка воронки; проверки как у ссылки воронки), а также `name`, `description`. Ответ — ключ. `400` — пустые `triggers`, `409` — имя занято |
| `GET /api/keywords/templates?q=&exclude_account_id=` | Ключи-источники для копирования: поиск по названию ключа и нику аккаунта, не больше 40. Поле `account_handle` — username аккаунта |
| `POST /api/accounts/{id}/funnel/replies/{kind}` | Добавить вариант ответа: `{text}`. `kind` — `comment` (под комментарием), `dm` (в директ по ключу), `greeting` / `greeting_yes` / `greeting_no` («Воронка директа»: приветствие и ответы на «да» / «нет»). `201` и весь блок `{variants, recent}`. `409` — такой текст уже есть, `400` — пусто, длинно, больше 20 вариантов или неизвестная подстановка |
| `PATCH /api/accounts/{id}/funnel/replies/{kind}/{variant_id}` | Править текст варианта: `{text}`. Ответ — весь блок. Новый текст обнуляет `sent`. `404` — варианта нет |
| `DELETE /api/accounts/{id}/funnel/replies/{kind}/{variant_id}` | Удалить вариант. Ответ — оставшийся блок |
| `POST /api/dev/seed_test_data` | Только для разработки: тестовые группы и аккаунты |
| `POST /api/dev/add_funnel?account_id=1` | Только для разработки: тестовые ключи в воронку аккаунта |

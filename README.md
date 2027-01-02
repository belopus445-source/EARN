# NOVADROP

Telegram-бот и Mini App в духе RubUp: ежедневный стриковый кейс, платные кейсы с открытыми шансами, мини-игры на Telegram Stars (`XTR`), задания, реферальная система, лидерборды, проверяемая честность (provably fair) и очередь выплат с hold на балансе.

- **Стек:** Python 3.11+, `aiogram 3.19`, `aiohttp 3.11`, `SQLAlchemy 2.0` (async) + `aiosqlite` (WAL). Фронтенд — чистые HTML/CSS/JS без сборки и CDN-зависимостей, кроме `telegram-web-app.js`.
- **Деньги:** только целые «искры» (`sparks`), **1 ⭐ = 100 sparks**. Множители и вероятности — в basis points (`10_000 bps = 1.0× / 100%`). Никакого `float` в расчёте выплат.
- **Сервер решает исход:** клиент присылает ставку и параметры, сервер считает HMAC-SHA256 от заранее опубликованного `sha256(server_seed)` и списывает/начисляет в одной транзакции с append-only журналом `wallet_txns`.

## Коротко: от нуля до запуска за 6 шагов

1. **Токен и свой ID:** в [@BotFather](https://t.me/BotFather) → `/newbot` → скопируй `BOT_TOKEN`. Узнай свой числовой Telegram ID (например, `@userinfobot`) — именно числовой ID, не `@username`.
2. **Конфиг:** `cp .env.example .env` и заполни минимум:
   ```dotenv
   BOT_TOKEN=123456:токен_от_BotFather
   ADMIN_IDS=123456789
   PAYLOAD_SECRET=<результат: openssl rand -hex 32>
   ENVIRONMENT=production
   BOT_MODE=polling
   ```
3. **HTTPS:** Telegram открывает Mini App только по `https://`. Для быстрого теста на своей машине/VPS: `cloudflared tunnel --url http://localhost:8080` → впиши выданный адрес в `PUBLIC_URL=https://….trycloudflare.com`. Для постоянного домена — Caddy/nginx перед `127.0.0.1:8080`, `PUBLIC_URL=https://твой-домен` и `TRUST_PROXY_HEADERS=true`.
4. **Старт:** `docker compose up -d --build` **или** `make install && .venv/bin/python run.py`. При старте бот сам регистрирует команды и кнопку меню «Открыть NOVADROP». Проверка: `curl https://твой-адрес/healthz` → `"status":"ok"`.
5. **Вход:** открой своего бота в Telegram → `/start` → кнопка **«Открыть NOVADROP»**. Если твой ID в `ADMIN_IDS`, в нижнем меню появится 6-я вкладка **⚙ Админ** (после изменения `.env` перезапусти сервер). Опционально `/newapp` в BotFather даёт прямую ссылку `t.me/<bot>/<app>`; для `/start` и кнопки меню она не нужна.
6. **Первые действия админа:** в **⚙ Админ → Промо** создай стартовый код; в **Игроки** ищи пользователя по TG ID (начисление без оборота, блок/разблок, его платежи и `charge_id`); в **Выплаты** открывай заявку → отправь внешний перевод → впиши `tx_ref` + отметь чекбокс → «Подтвердить» (или «Отклонить» для возврата hold); в **Система** следи за обязательством `balance + hold`, GGR и net cash, ротируй seed и делай возврат Stars по `charge_id`.

Без Telegram (проверка в браузере): на **Windows** — `py -3 start_windows.py` (см. ниже, всё сделает сам); на Linux/macOS — `make install-dev && make dev`, в другом терминале `make grant UID=900001 STARS=500`, открыть `http://localhost:8080` (если задать `ADMIN_IDS=900001` в `.env`, вкладка **⚙ Админ** видна и в dev-входе).

## Что внутри

| Блок | Реализация |
|---|---|
| Ежедневный кейс | Серия дней 1–7 по таймзоне `DAILY_TZ` (по умолчанию `Europe/Moscow`), рост награды, «Щит серии» при пропуске ровно 1 дня, на 7-й день — гарантированный Осколок Новы + денежная часть (после 50 ⭐ оборота за всё время, иначе уходит в бонус против мультиаккаунтов) |
| Платные кейсы | «Искра» 15 ⭐ (до 75 ⭐), «Пульсар» 50 ⭐ (до 300 ⭐), «Супернова» 150 ⭐ (до 900 ⭐). Верхняя оценка EV с учётом предметов ≤ 97% цены — проверяется при импорте и в тестах |
| Инвентарь | 5 Осколков Новы → ключ «Супернова» (открытие без списания баланса); Щиты серии; Ключи хранятся в БД |
| Mines 5×5 | 1 / 3 / 5 / 10 мин, частичный Fisher–Yates из HMAC, множитель `C(25,m) / C(25−k,m) × 0.97` с потолком `100×`, кэшаут от 1 кристалла, автокэшаут при полном поле и при истечении `MINES_ROUND_TTL_SEC` (если открыт ≥1 кристалл; иначе сгорание ставки) |
| Комета (dice) | `roll ∈ [0..99]`, шанс 5–95%, «меньше» (`roll < chance`) / «больше» (`roll ≥ 100 − chance`), `mult_bps = floor(100 × 9700 / chance)` |
| Орбита (wheel) | 3 режима: Спокойный (RTP 95.70%), Баланс (96.90%), Волатильный (94.80%), сектора в SVG пропорциональны весам `10_000` |
| Пополнение Stars | Пакеты 25 / 50 / 100 / 250 / 500 ⭐ (бонус 0–8%). Подписанный HMAC `invoice_payload` ≤ 128 байт, `pre_checkout_query` ≤ 7 с, зачисление только по `successful_payment`, идемпотентность по `telegram_payment_charge_id` |
| Возвраты Stars | Обработка `refunded_payment` + админ-команда `/refund <charge_id>` (`refundStarPayment`). Если средства уже разыграны — остаток уходит в `debt_sparks`, блокирует игру/выплаты и гасится первым при следующем пополнении |
| Выплаты | Заявка → атомарный hold (`balance → locked`) → проверка оператором в боте → `/approve <id> <tx_ref>` (списание hold + референс перевода) или `/reject` / отмена пользователем (возврат hold). Мин. 25 ⭐, комиссия 2% (мин. 1 ⭐), пауза 5 мин между заявками, дневной лимит 5 000 ⭐ по созданным заявкам (включая отменённые/отклонённые — антиспам), TON-адрес проверяется по CRC16-XMODEM |
| Анти-отмыв бонусов | Оборот перед выплатой: `1×` базы Stars-пополнения, `3×` бонусов/промокодов/заданий/ежедневного кейса/рефералки. Любая ставка или платный кейс уменьшает остаток оборота на сумму ставки |
| Рефералка | Диплинк `?start=ref_<tg_id>`: `+3 ⭐` при первых `10 ⭐` оборота друга + `5%` с базы его Stars-пополнений (с оборотом `3×`). Без self-ref, взаимных пар A↔B и перепривязки после первой ставки/депозита или спустя 7 дней |
| Задания и промо | Вход за день, 3 завершённых раунда от 1 ⭐ за день, активация 1 друга, подписка на канал (`getChatMember`, скрыто, пока не задан `REQUIRED_CHANNEL`). Промокоды с лимитом активаций, TTL, мин. оборотом и диплинком `?start=promo_<CODE>` |
| Админ-панель в Mini App | Вкладка **⚙ Админ** для `ADMIN_IDS`: KPI (`balance+hold`, очередь, GGR, net cash), очередь выплат с фильтрами и модалкой approve (`tx_ref` + чекбокс отправки) / reject, карточка игрока с выдачей искр и блокировкой, создание/пауза промокодов, ротация seed, `refundStarPayment` по `charge_id` и фильтруемый audit log. Те же сервисы, что у админ-команд бота |
| Топ и лента | Топ по чистому выигрышу / обороту / активным рефералам с маскированными именами; live-лента дропов ≥1.5× или epic+ |
| Provably fair | Commitment активного seed виден до игры; свой `client_seed` (сброс `nonce`, запрещён при активном Mines); `/seed_rotate` раскрывает старый seed (запрещена, пока на нём есть активные Mines); проверка в Mini App, `/api/fairness/verify` и офлайн `scripts/verify_fairness.py` |

## Быстрый старт

### Windows: тест одной командой (без `make` и Docker)

1. Поставь **64-bit Python 3.11–3.13** с [python.org/downloads](https://www.python.org/downloads/) (в установщике оставь включённым **py launcher** / **Add python.exe to PATH**; версию из Microsoft Store лучше не использовать).
2. Скачай репозиторий (ZIP → распакуй, либо `git clone`) и открой **PowerShell** или **cmd** в папке проекта.
3. Запусти:
   ```bat
   py -3 start_windows.py
   ```
   (или двойной клик / команда `start_windows.bat`). Скрипт на чистом stdlib сам создаст `.venv`, поставит `requirements.txt` (включая `tzdata` для `ZoneInfo("Europe/Moscow")` на Windows), создаст `.env` со сгенерированным `PAYLOAD_SECRET`, `ENVIRONMENT=development`, `HOST=127.0.0.1`, `ALLOW_DEV_AUTH=true` и `ADMIN_IDS=900001`, при первом создании БД выдаст `500 ⭐` тестовому `900001`, откроет браузер и запустит `run.py`.
   - **Админ в браузере (есть «⚙ Админ»):** `http://localhost:8080/?dev_user=900001`
   - **Обычный игрок (без админки):** `http://localhost:8080/?dev_user=900002`
   - Остановка: `Ctrl+C` в окне консоли. Повторный запуск использует кэш зависимостей и не перезаписывает уже настроенный `BOT_TOKEN`/`PORT`.
   - Полезные флаги: `--uid <твой_TG_ID>` (добавит его в `ADMIN_IDS` и выдаст тестовый банкролл), `--grant 100` (доначислить 100 ⭐), `--port 8090`, `--no-browser`, `--no-install`, `--reset-db`.
   - Ручной запуск без лаунчера: `py -3 -m venv .venv` → `.venv\Scripts\python.exe -m pip install -r requirements.txt` → скопировать `.env.example` в `.env` → `.venv\Scripts\python.exe run.py`.
   - Тесты на Windows: `.venv\Scripts\python.exe -m pip install -r requirements-dev.txt` → `.venv\Scripts\python.exe -m pytest`.
4. **Чтобы открыть Mini App именно внутри Telegram с Windows:** в отдельном окне `cloudflared tunnel --url http://localhost:8080`, затем `py -3 start_windows.py --bot-token <токен_BotFather> --admin-id <твой_TG_ID> --public-url https://<выданный-адрес>.trycloudflare.com` (либо впиши `BOT_TOKEN`, `ADMIN_IDS`, `PUBLIC_URL` в `.env` Блокнотом — UTF-8 с BOM поддерживается — и перезапусти `py -3 start_windows.py`). Бот сам поставит кнопку меню; дальше `/start` в боте.

### 1. Локально в браузере (без Telegram, dev-вход)

```bash
make install-dev
make dev
# открыть http://localhost:8080
# выдать тестовому браузерному пользователю 900001 банкролл:
make grant UID=900001 STARS=500
```

В dev-режиме (`ALLOW_DEV_AUTH=true` и пустой `Telegram.WebApp.initData`) фронтенд отправляет `X-Dev-User-Id`. В `ENVIRONMENT=production` старт с `ALLOW_DEV_AUTH=true` запрещён конфигурацией.

### 2. Боевой запуск с Telegram и Stars

1. Создай бота в [@BotFather](https://t.me/BotFather) (`/newbot`), получи `BOT_TOKEN` и свой числовой Telegram ID (например, через `@userinfobot`).
2. Подними HTTPS на порт `8080`: обратный прокси (nginx/Caddy) с доменом **или** туннель для теста:
   ```bash
   cloudflared tunnel --url http://localhost:8080
   ```
   Telegram требует `https://` для кнопки Mini App и webhook.
3. Заполни `.env` из шаблона:
   ```bash
   cp .env.example .env
   ```
   ```dotenv
   BOT_TOKEN=123456:реальный_токен
   PUBLIC_URL=https://novadrop.твой-домен.tld
   ADMIN_IDS=123456789
   PAYLOAD_SECRET=<openssl rand -hex 32>
   ENVIRONMENT=production
   TRUST_PROXY_HEADERS=true
   BOT_MODE=polling
   # Опционально — задание на подписку (бот должен видеть участников канала):
   REQUIRED_CHANNEL=@novadrop_news
   CHANNEL_URL=https://t.me/novadrop_news
   ```
4. Запусти:
   ```bash
   .venv/bin/pip install -r requirements.txt
   .venv/bin/python run.py
   ```
   При старте бот сам ставит команды и кнопку меню `MenuButtonWebApp` (если `PUBLIC_URL` на `https://`). `/start` выдаёт inline-кнопку `web_app`.
5. **Опционально — прямая ссылка `t.me/<bot>/<app>`:** в BotFather `/newapp` → загрузи иконку `webapp/favicon.svg` (или PNG 640×360), укажи `PUBLIC_URL`. Для работы через inline-`/start` и кнопку меню регистрация `/newapp` не обязательна.

### Docker

```bash
cp .env.example .env   # заполнить BOT_TOKEN, PUBLIC_URL, ADMIN_IDS, PAYLOAD_SECRET
docker compose up -d --build
docker compose logs -f novadrop
```

Данные SQLite лежат в volume `novadrop_data` (`/app/data/novadrop.db`, WAL + `-shm`). Контейнер работает под non-root UID `10001` и имеет `/healthz` healthcheck.

## Команды бота

### Игрок

| Команда | Что делает |
|---|---|
| `/start [ref_<id>\|promo_<CODE>]` | Создаёт/обновляет профиль, привязывает реферера при первом входе, открывает Mini App |
| `/app` | Кнопка Mini App |
| `/balance` | Баланс, hold, остаток оборота, удержание возврата, серия |
| `/promo <CODE>` | Активирует промокод |
| `/payout <звёзды> <TON-адрес\|@username>` | Создаёт заявку на выплату (hold) прямо из чата |
| `/fair` | Commitment активного seed, `client_seed`, `nonce` |
| `/help` | Справка по правилам, лимитам и командам |

### Админ (`ADMIN_IDS`)

| Команда | Назначение |
|---|---|
| `/admin` | Пользователи, обязательства по балансам, hold, очередь, оборот, игровой GGR, net cash после обязательств, активные XTR, chargeback-дефициты |
| `/payouts` | Старейшие 10 заявок с карточками: inline «Отклонить» возвращает hold сразу; «Подтвердить» выдаёт готовую строку `/approve` |
| `/approve <id≥6hex> <tx_ref> [заметка]` | Подтверждает выплату с референсом перевода, списывает hold, пишет audit log, уведомляет игрока |
| `/reject <id≥6hex> [причина]` | Отклоняет заявку и возвращает весь hold на баланс |
| `/promo_create <CODE> <⭐> <лимит> [мин_оборот ⭐] [часы]` | Создаёт промокод (награда 1–10 000 ⭐, лимит 1–100 000) |
| `/grant <tg_id> <⭐>` | Начисление оператором через `wallet_txns` + `audit_logs` |
| `/block <tg_id> [причина]` / `/unblock <tg_id>` | Блокировка новых действий; завершение уже начатых раундов и возврат hold при отклонении проходят штатно |
| `/seed` / `/seed_rotate` | Текущий commitment / ротация с раскрытием предыдущего seed |
| `/refund <telegram_charge_id>` | Возврат Stars через `refundStarPayment`; списание баланса выполняет обработчик `refunded_payment` (без двойного списания) |

Подтверждение выплаты намеренно stateless (переживает рестарт без FSM): **сначала** оператор отправляет внешний перевод, **затем** подтверждает его референс командой `/approve`. При `debt_sparks > 0` у игрока `/approve` отклоняется: сначала `/reject` возвращает hold, затем удержание гасится пополнением или корректировкой.

### Админ-панель в Mini App (`/api/admin/*`)

- **Доступ:** роль берётся только из `ADMIN_IDS` в окружении сервера (не хранится в БД и не принимается от клиента). Каждый запрос `/api/admin/*` проходит проверку подписи `initData` (или dev-ID при `ALLOW_DEV_AUTH`) и членства `user_id in ADMIN_IDS`; остальным — `403 ADMIN_ONLY`. Отдельный rate-limit: `40` запросов / 10 с на оператора.
- **Выплаты:** фильтры `Очередь / Выплачено / Отклонено / Все` (API: `pending | approved | rejected | cancelled | all`, `limit` 1–50). Карточка показывает баланс/hold/оборот/`debt_sparks` игрока; approve требует `tx_ref` `[A-Za-z0-9+/=_:.-]{3,128}`, чекбокс отправки и `debt_sparks == 0`; reject возвращает hold. Короткий префикс ID `6–32 hex` принимается только при однозначном совпадении (`AMBIGUOUS_PAYOUT_ID` иначе).
- **Игроки:** поиск по TG ID только среди уже запустивших бота/Mini App (`404 USER_NOT_FOUND` против опечаток), начисление `1–10 000 ⭐` с `wager_req=0` + `AuditLog`, блок/разблок (админа заблокировать нельзя — `409 CANNOT_BLOCK_ADMIN`), последние заявки и Stars-платежи с кнопкой переноса `charge_id` в форму возврата.
- **Промо:** создание (`1–10 000 ⭐`, лимит `1–100 000`, мин. оборот `0–100 000 ⭐`, TTL `1–2160 ч` или бессрочно), статусы `active / paused / exhausted / expired`, пауза/включение и готовая ссылка `https://t.me/<bot>?start=promo_<CODE>` (или `/start promo_<CODE>`, пока username бота не получен).
- **Система:** полные метрики `/admin`, ротация seed с подтверждением и показом раскрытого seed, `refundStarPayment` вне транзакции БД (таймаут 12 с, ошибка Bot API → `409 REFUND_API_ERROR`, таймаут → `504 REFUND_TIMEOUT`; запись `stars_refund_requested` только при успешном вызове) и audit log с фильтром `?target_id=`.
- **Надёжность форм:** у форм начисления, блокировки, создания промо, ротации и решения по выплате ключ идемпотентности сохраняется до успеха или изменения полей — повтор после сетевого таймаута читает сохранённый результат, а не начисляет дважды. DM игроку отправляется **после** коммита и best-effort: если бот офлайн или игрок заблокировал бота, решение в БД не откатывается, а повтор по `Idempotency-Key` не шлёт DM заново. Бот и Mini App используют общий `novadrop/services/admin_ops.py`.

| Метод и путь | Назначение |
|---|---|
| `GET /api/admin/overview` | Метрики, активный seed, старейшие 8 заявок, статус бота |
| `GET /api/admin/payouts?status=&limit=` · `POST /api/admin/payouts/review` | Очередь/история · `{payout_id, approve, tx_ref?, note?}` |
| `GET /api/admin/users?tg_id=` · `POST /api/admin/users/grant` · `POST /api/admin/users/block` | Карточка · `{tg_id, amount_sparks, note?}` · `{tg_id, is_blocked, reason?}` |
| `GET /api/admin/promos` · `POST /api/admin/promos/create` · `POST /api/admin/promos/active` | Список · создание · `{code, is_active}` |
| `POST /api/admin/seed/rotate` · `POST /api/admin/stars/refund` · `GET /api/admin/audit?limit=&target_id=` | Ротация · `{charge_id}` · журнал |

## Проверка честности

До раунда публикуется `public_hash = sha256(ascii(server_seed_hex))`. Каждый draw использует:

```text
digest = HMAC_SHA256(key = ascii(server_seed_hex),
                     msg = utf8("{client_seed}:{seed_id}:{nonce}:{cursor}"))
u64    = big_endian(digest[0:8])
limit  = 2^64 - (2^64 % bound)
if u64 >= limit: cursor += 1 и повторить (rejection sampling без modulo bias)
else: value = u64 % bound
```

- **Комета:** `roll = uniform_below(100, cursor=0)`.
- **Орбита / платный кейс:** `roll = uniform_below(10_000, cursor=0)`, обход кумулятивных весов.
- **Mines:** для `i = 0 .. mines−1`: `j = i + uniform_below(25 − i, cursor)`, `swap(cells[i], cells[j])`; мины — `sorted(cells[:mines])`.
- **Ежедневный кейс:** бонус `min + uniform_below(max − min + 1, cursor=1)`; шанс предмета `uniform_below(10_000, cursor=2) < item_chance_bps`.

После `/seed_rotate` любой раунд/кейс проверяется кнопкой в Mini App или офлайн без зависимостей:

```bash
python3 scripts/verify_fairness.py \
  --public-hash <commitment> --server-seed <revealed_hex> \
  --client-seed <client_seed> --seed-id 1 --nonce 3 \
  --game mines --bet-sparks 500 --mines-count 3 --revealed 2,7,19
```

Тест `test_standalone_cli_matches_runtime_engine` сверяет standalone-скрипт с боевым движком на одинаковых seed.

## HTTP API

Авторизация: заголовок `X-Telegram-Init-Data` (HMAC по спецификации Telegram, проверка дубликатов полей и свежести `auth_date ≤ INIT_DATA_MAX_AGE_SEC`). `initData` никогда не принимается в query-string. Мутирующие эндпоинты принимают `Idempotency-Key` (`8–80` символов `[A-Za-z0-9._:-]`): запись `(user_id, key, request_hash, response_json)` коммитится в одной транзакции с операцией; повтор с другим телом даёт `409 IDEMPOTENCY_CONFLICT`.

| Метод и путь | Назначение |
|---|---|
| `GET /healthz` | Проверка процесса и `SELECT 1` |
| `GET /api/config` | Публичные лимиты, флаг `bot_enabled`, `dev_auth` |
| `POST /api/bootstrap` | Полный снимок: профиль, кошелёк, daily, кейсы, инвентарь, задания, пакеты, выплаты, активный Mines, история, live-дропы, fairness |
| `POST /api/cases/daily` · `POST /api/cases/open` · `POST /api/inventory/craft` | Ежедневный кейс, платный/за ключ кейс, крафт ключа |
| `POST /api/games/dice` · `POST /api/games/wheel` | Мгновенные раунды |
| `POST /api/games/mines/start` · `/reveal` · `/cashout` · `GET /api/games/mines/state` | Жизненный цикл Mines; `/reveal` одной клетки и `/cashout` раунда естественно идемпотентны |
| `POST /api/tasks/claim` · `POST /api/promo/redeem` · `GET /api/leaderboard?board=` | Прогрессия |
| `POST /api/wallet/invoice` · `GET /api/history` | `create_invoice_link(XTR)` и журнал |
| `POST /api/payouts/request` · `POST /api/payouts/cancel` | Заявки на выплату |
| `GET /api/fairness` · `POST /api/fairness/client-seed` · `GET /api/fairness/verify?kind=round\|case&id=` | Provably fair |
| `POST <WEBHOOK_PATH>` | При `BOT_MODE=webhook`: проверка `X-Telegram-Bot-Api-Secret-Token` |

Лимиты тела: `64 КиБ` на HTTP (`413`), `16 КиБ` / `32` ключа на JSON-объект. Rate-limit в памяти (bounded `OrderedDict` на 50k ключей): `150` запросов / 10 с на IP, плюс отдельные окна на пользователя для игр, кейсов, бонусов и кошелька.

## Тесты и проверки

```bash
make check        # ruff + node --check webapp/app.js + compileall + pytest
make backup       # онлайн-бэкап SQLite (backup API + PRAGMA integrity_check, хранит 14 копий)
```

Покрыто 47 тестовыми функциями (включая `test_windows_bootstrap.py`: UTF-8 BOM/CRLF из Блокнота, сохранение `BOT_TOKEN`/`PAYLOAD_SECRET`/`PORT` в существующем `.env`, перевод безтокенового production-конфига в dev, отпечаток зависимостей и import-probe с `ZoneInfo("Europe/Moscow")`, а также `test_admin_panel.py`: `401`/`403 ADMIN_ONLY` на всех `/api/admin/*` для анонима и игрока, метрики обязательств, approve/reject по префиксу ID, `TX_REF_REQUIRED` / `DEBT_ACTIVE` / `AMBIGUOUS` и replay, начисление без двойного кредита, `CANNOT_BLOCK_ADMIN`, пауза/исчерпание промо, блок ротации при активном Mines и `verified: true` после неё, `BOT_UNAVAILABLE` / `REFUND_API_ERROR` / успешный `refundStarPayment` с одним audit-следом, post-commit DM при запрещённом боте без отката решения и без повторной отправки на replay): HMAC-подпись `initData` (подмена, дубли, TTL, skew), CRC16 TON-адресов, отсутствие modulo bias и сверка standalone-верификатора, RTP кейсов/колеса, конкурентные списания без отрицательного баланса и сверка `sum(ledger.delta) == balance`, Mines (буст, кэшаут, повторный кэшаут, полное поле, TTL-sweep, блокировка ротации), ежедневная серия и щит, крафт и открытие за ключ, промо-лимиты, задания, реферальная активация, XTR pre-checkout/зачисление/повтор/chargeback-дефицит, hold/отмена/reject/approve выплат, сквозной HTTP-прогон с реальным `cleanup_ctx` и webhook-secret, а также апдейты aiogram через `dp.feed_update` поверх in-memory Bot API транспорта (`prime_bot_identity`, `/start ref_…`, pre-checkout accept/reject, `successful_payment` + replay, `/refund` + `refunded_payment` с алертом о дефиците, `/payout` в `@username` и алфавитно-цифровой TON-адрес, защита admin-команд и inline `po:*`, stateless `ask_approve`, `/approve`, `/promo_create`, `/block`/`/unblock`).

## Эксплуатационные заметки и отказные режимы

- **Куда Telegram не даёт выводить Stars:** Bot API принимает `XTR` за цифровые товары и умеет `refundStarPayment` по конкретному `telegram_payment_charge_id`, но не переводит Stars произвольному пользователю. Поэтому «выплаты» реализованы как hold + ручная/внешняя отправка (TON или договорённый канал `@username`) с обязательным `tx_ref`, а для Stars-пополнений есть `/refund`. Проверь правила Telegram Stars для цифровых товаров и местные требования к играм на деньги до публичного запуска.
- **Резерв под выплаты:** `/admin` показывает `balance + locked` — это обязательство перед игроками. Внешняя ликвидность оператора должна покрывать его и очередь с учётом возможного джекпота (макс. выплата раунда — `100 000 ⭐`, потолок ставки — `1 000 ⭐`).
- **Один процесс для SQLite:** `BEGIN IMMEDIATE` + WAL убирают lost-update гонки внутри процесса, но для горизонтального масштабирования переведи `DATABASE_URL` на PostgreSQL (`postgresql+asyncpg://`, драйвер `asyncpg` + Alembic-миграции) и вынеси rate-limit в Redis. Без `PAYLOAD_SECRET` подписи счетов выводятся из `BOT_TOKEN`; при смене токена старые неоплаченные счета перестанут проходить.
- **Прокси:** включай `TRUST_PROXY_HEADERS=true` только за доверенным reverse-proxy, который перезаписывает `X-Forwarded-For`, иначе клиент подменит IP для IP-лимита (per-user лимиты всё равно останутся).

| Симптом / код | Причина | Действие |
|---|---|---|
| Кнопка Mini App не приходит / в тексте просьба про `PUBLIC_URL` | `PUBLIC_URL` не `https://` — Bot API отклоняет HTTP `WebAppInfo` | Подними HTTPS и перезапусти |
| `UNAUTHORIZED` / «Сессия Mini App устарела» | `auth_date` старше `INIT_DATA_MAX_AGE_SEC` или часы сервера уехали >60 с | NTP на сервере; переоткрыть Mini App из бота |
| `BOT_UNAVAILABLE` | Пустой `BOT_TOKEN` или `BOT_MODE=disabled` | Заполнить токен, выбрать `polling`/`webhook`, перезапустить |
| `CHANNEL_CHECK_FAILED` | Бот не видит канал или неверный `REQUIRED_CHANNEL` | Добавить бота в канал админом/проверить `@name` или `-100…` |
| `WAGER_INCOMPLETE` / `DEBT_ACTIVE` | Остаток оборота бонуса/депозита или дефицит после chargeback | Сделать ставок на остаток / пополнить для погашения `debt_sparks` |
| `ACTIVE_ROUNDS_ON_SEED` при `/seed_rotate` | На текущем seed висят активные Mines | Дождаться кэшаута или `MINES_ROUND_TTL_SEC` (maintenance loop разбирает каждые 15 с) |
| `DB_BUSY` (503) | Короткая конкуренция за SQLite writer lock | Повторить с тем же `Idempotency-Key`; при росте нагрузки — PostgreSQL |
| «Оплаченный счёт требует ручной сверки» | Платёж прошёл, но payload/сумма/владелец не сошлись | Сверить `charge_id` в логах/`audit_logs`, выдать `/grant` или сделать `/refund` |

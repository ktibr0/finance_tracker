# Finance Tracker Bot

[English](#english) | [Русский](#русский)

---

## English

Telegram bot for tracking expenses and income with AI-powered categorization, scheduled payments, and visualization.

## Features

- **Expense tracking** — send a message like "500 rubles for coffee" or a voice message
- **Income tracking** — record income with source categorization (salary, freelance, etc.)
- **Balance report** — monthly income vs expense comparison with detailed breakdown
- **AI categorization** — automatic expense categorization via Ollama
- **Voice input** — transcribe voice messages via a local transcription service
- **Statistics** — daily, weekly, monthly reports with category breakdowns
- **Charts** — bar charts, line graphs, and pie charts for visual analysis
- **PDF export** — export expenses and income to a formatted PDF report
- **Budget report** — monthly budget PDF (plan vs actual via scheduled payments)
- **Custom categories** — add, rename, or delete expense categories
- **Scheduled payments** — recurring and one-time planned operations with reminders
- **Record correction** — edit previously saved expenses and income (amount, description, date, category)
- **Multi-currency** — choose display currency (RUB, USD, KRW)
- **Timezone support** — per-user timezone for correct date/time display
- **Flexible time periods** — view expenses for any time range

## Commands

| Command | Description |
|---------|-------------|
| `/start` | Start the bot and see available commands |
| `/help` | Show detailed help message |
| `/today` | Today's expenses grouped by category |
| `/week` | This week's expenses with daily breakdown |
| `/month` | This month's expenses with weekly breakdown |
| `/category <name>` | Expenses for a specific category |
| `/stats` | Category statistics for the current month |
| `/chart` | Generate charts (bar, line, pie) |
| `/export` | Export all expenses and income to PDF |
| `/budget` | Monthly budget report as PDF (plan vs actual) |
| `/categories` | Manage your categories |
| `/income` | Add an income record (amount → source → description) |
| `/incomes` | List income for the current month |
| `/balance` | Monthly balance (income minus expenses) |
| `/payments` | Manage scheduled/recurring payments and reminders |
| `/correct` | Edit saved expenses or income records |
| `/timezone` | Set your timezone (UTC offset → city) |
| `/currency` | Choose display currency (RUB, USD, KRW) |

## Requirements

- Python 3.11+
- Docker and Docker Compose
- Ollama instance with `qwen3.5:9b` model (or compatible)
- **Transcription service** (optional) — local network service for voice-to-text. Configured via `TRANSCRIPTION_SERVICE_URL` in `.env`. If not set, voice input is disabled.

## Installation

1. **Clone the repository**
   ```bash
   git clone https://github.com/ktibr0/finance_tracker.git
   cd finance_tracker
   ```

2. **Configure environment variables**
   ```bash
   cp .env.example .env
   ```

   Edit `.env` with your settings:
   ```env
   TELEGRAM_BOT_TOKEN=your_bot_token_here
   USER_IDS=123456789,987654321  # Optional: restrict access to specific users
   DATABASE_URL=sqlite:////app/data/expenses.db
   OLLAMA_BASE_URL=http://ollama:11434
   OLLAMA_MODEL=qwen3.5:9b
   TRANSCRIPTION_SERVICE_URL=http://transcription:8001/transcribe_text
   LOG_LEVEL=INFO
   ```

3. **Start with Docker Compose**
   ```bash
   docker-compose up -d
   ```

4. **Check logs**
   ```bash
   docker-compose logs -f telegram_budget_bot
   ```

## Architecture

```
┌─────────────┐     ┌──────────────┐     ┌─────────────┐
│  Telegram   │────>│   aiogram    │────>│  SQLAlchemy  │
│     Bot     │     │   (async)    │     │   (async)   │
└─────────────┘     └──────────────┘     └─────────────┘
       │                    │
       │ voice              │ text
       v                    v
┌──────────────┐     ┌──────────────┐
│ Transcription│     │  Ollama AI   │
│  Service     │     │  (Categorize)│
│ (local net)  │     └──────────────┘
└──────────────┘

┌──────────────┐     ┌──────────────┐
│  APScheduler │     │   ReportLab  │
│ (reminders)  │     │   (PDF gen)  │
└──────────────┘     └──────────────┘
```

## Technology Stack

- **Bot Framework**: aiogram 3.x (async Telegram bot framework)
- **Database**: SQLAlchemy 2.0 with aiosqlite (async SQLite)
- **AI**: Ollama with qwen3.5 model
- **Visualization**: matplotlib, reportlab
- **Scheduler**: APScheduler (payment reminders)
- **Async**: asyncio, aiohttp

## Project Structure

```
budget_bot/
├── bot.py                    # Entry point
├── config.py                 # Settings (Pydantic, .env)
├── states.py                 # All FSM classes
├── middlewares.py            # Auth middleware
├── db/
│   ├── models.py             # SQLAlchemy models
│   ├── engine.py             # engine, async_session_maker, init_database()
│   └── migrations.py         # Auto-migrations (inspects existing schema)
├── services/
│   ├── ai.py                 # Ollama expense extraction
│   ├── transcription.py      # Voice-to-text via external API
│   ├── charts.py             # matplotlib charts (bar, pie, line)
│   ├── export.py             # ReportLab PDF generation
│   ├── timezone.py           # Per-user timezone (zoneinfo)
│   ├── currency.py           # Multi-currency support
│   └── scheduler.py          # APScheduler payment reminders
├── managers/
│   ├── user.py               # User CRUD
│   ├── expense.py            # Expense CRUD and stats
│   ├── category.py           # Category CRUD and defaults
│   ├── income.py             # Income CRUD and stats
│   └── scheduled_payment.py  # Scheduled payment CRUD
├── handlers/
│   ├── __init__.py           # Router registration (order matters!)
│   ├── base.py               # /start, /help
│   ├── expense.py            # Expense commands + text/voice input
│   ├── category.py           # /categories CRUD
│   ├── chart.py              # /chart
│   ├── export.py             # /export
│   ├── income.py             # /income, /incomes
│   ├── payment.py            # /payments + reminders
│   ├── balance.py            # /balance
│   ├── budget.py             # /budget (PDF)
│   ├── correction.py         # /correct (edit records)
│   ├── timezone.py           # /timezone
│   └── currency.py           # /currency
├── keyboards/
│   ├── common.py             # Confirmation keyboards
│   ├── category.py           # Category keyboards
│   ├── chart.py              # Chart period/type keyboards
│   ├── income.py             # Income keyboards
│   ├── payment.py            # Payment keyboards
│   └── timezone.py           # Timezone keyboards
├── .env.example
├── requirements.txt
├── Dockerfile
└── docker-compose.yaml
```

## Contributing

Contributions are welcome! Feel free to submit issues or pull requests.

## License

MIT License - feel free to use this project for personal or commercial purposes.

---

## Русский

Telegram бот для учета расходов и доходов с AI-категоризацией, плановыми платежами и визуализацией.

## Возможности

- **Учет расходов** — отправьте сообщение типа "500 рублей на кофе" или голосовое сообщение
- **Учет доходов** — записывайте доходы с категоризацией по источнику (зарплата, фриланс и т.д.)
- **Баланс** — ежемесячный отчет: доходы минус расходы с разбивкой
- **AI-категоризация** — автоматическая категоризация расходов через Ollama
- **Голосовой ввод** — распознавание голосовых сообщений через локальный сервис транскрибации
- **Статистика** — ежедневные, еженедельные, ежемесячные отчеты с разбивкой по категориям
- **Графики** — гистограммы, линейные графики, круговые диаграммы
- **Экспорт в PDF** — экспорт расходов и доходов в PDF
- **Бюджетный отчет** — ежемесячный бюджетный PDF (план/факт по плановым операциям)
- **Кастомные категории** — добавляйте, переименовывайте и удаляйте категории расходов
- **Плановые операции** — регулярные и разовые операции с напоминаниями
- **Корректировка записей** — редактирование сохраненных расходов и доходов (сумма, описание, дата, категория)
- **Мультивалютность** — выбор валюты отображения (RUB, USD, KRW)
- **Часовые пояса** — индивидуальная настройка часового пояса
- **Гибкие периоды** — просмотр расходов за любой период

## Команды

| Команда | Описание |
|---------|----------|
| `/start` | Запустить бота и увидеть доступные команды |
| `/help` | Показать подробную справку |
| `/today` | Расходы за сегодня по категориям |
| `/week` | Расходы за неделю с разбивкой по дням |
| `/month` | Расходы за месяц с разбивкой по неделям |
| `/category <имя>` | Расходы по конкретной категории |
| `/stats` | Статистика по категориям за месяц |
| `/chart` | Построить графики (гистограмма, линия, круговая) |
| `/export` | Экспортировать расходы и доходы в PDF |
| `/budget` | Бюджетный отчет за месяц в PDF (план/факт) |
| `/categories` | Управление категориями |
| `/income` | Добавить доход (сумма → источник → описание) |
| `/incomes` | Список доходов за месяц |
| `/balance` | Баланс за месяц (доходы минус расходы) |
| `/payments` | Управление плановыми операциями и напоминаниями |
| `/correct` | Редактирование сохраненных расходов или доходов |
| `/timezone` | Установить часовой пояс (UTC-смещение → город) |
| `/currency` | Выбрать валюту отображения (RUB, USD, KRW) |

## Требования

- Python 3.11+
- Docker и Docker Compose
- Ollama с моделью `qwen3.5:9b` (или совместимая)
- **Сервис транскрибации** (опционально) — локальный сетевой сервис для распознавания речи. URL настраивается через `TRANSCRIPTION_SERVICE_URL` в `.env`. Если не настроен, голосовой ввод недоступен.

## Установка

1. **Клонируйте репозиторий**
   ```bash
   git clone https://github.com/ktibr0/finance_tracker.git
   cd finance_tracker
   ```

2. **Настройте переменные окружения**
   ```bash
   cp .env.example .env
   ```

   Отредактируйте `.env`:
   ```env
   TELEGRAM_BOT_TOKEN=ваш_токен_бота
   USER_IDS=123456789,987654321  # Опционально: ограничить доступ
   DATABASE_URL=sqlite:////app/data/expenses.db
   OLLAMA_BASE_URL=http://ollama:11434
   OLLAMA_MODEL=qwen3.5:9b
   TRANSCRIPTION_SERVICE_URL=http://transcription:8001/transcribe_text
   LOG_LEVEL=INFO
   ```

3. **Запустите через Docker Compose**
   ```bash
   docker-compose up -d
   ```

4. **Проверьте логи**
   ```bash
   docker-compose logs -f telegram_budget_bot
   ```

## Архитектура

```
┌─────────────┐     ┌──────────────┐     ┌─────────────┐
│  Telegram   │────>│   aiogram    │────>│  SQLAlchemy  │
│     Bot     │     │   (async)    │     │   (async)   │
└─────────────┘     └──────────────┘     └─────────────┘
       │                    │
       │ голос              │ текст
       v                    v
┌──────────────┐     ┌──────────────┐
│Транскрибация │     │  Ollama AI   │
│  Сервис      │     │(Категоризация)│
│ (лок. сеть)  │     └──────────────┘
└──────────────┘

┌──────────────┐     ┌──────────────┐
│  APScheduler │     │   ReportLab  │
│ (напоминания)│     │  (генерация  │
│              │     │    PDF)      │
└──────────────┘     └──────────────┘
```

## Технологии

- **Фреймворк бота**: aiogram 3.x (async Telegram)
- **База данных**: SQLAlchemy 2.0 с aiosqlite (async SQLite)
- **AI**: Ollama с моделью qwen3.5
- **Визуализация**: matplotlib, reportlab
- **Планировщик**: APScheduler (напоминания о платежах)
- **Асинхронность**: asyncio, aiohttp

## Структура проекта

```
budget_bot/
├── bot.py                    # Точка входа
├── config.py                 # Настройки (Pydantic, .env)
├── states.py                 # Все FSM-классы
├── middlewares.py            # Middleware авторизации
├── db/
│   ├── models.py             # SQLAlchemy модели
│   ├── engine.py             # engine, async_session_maker, init_database()
│   └── migrations.py         # Авто-миграции (инспекция существующей схемы)
├── services/
│   ├── ai.py                 # Извлечение данных из текста (Ollama)
│   ├── transcription.py      # Голос-в-текст через внешний API
│   ├── charts.py             # Графики matplotlib (bar, pie, line)
│   ├── export.py             # Генерация PDF (ReportLab)
│   ├── timezone.py           # Часовые пояса пользователей (zoneinfo)
│   ├── currency.py           # Поддержка нескольких валют
│   └── scheduler.py          # Напоминания APScheduler
├── managers/
│   ├── user.py               # CRUD пользователей
│   ├── expense.py            # CRUD расходов и статистика
│   ├── category.py           # CRUD категорий и значения по умолчанию
│   ├── income.py             # CRUD доходов и статистика
│   └── scheduled_payment.py  # CRUD плановых операций
├── handlers/
│   ├── __init__.py           # Регистрация роутеров (порядок важен!)
│   ├── base.py               # /start, /help
│   ├── expense.py            # Команды расходов + текстовый/голосовой ввод
│   ├── category.py           # /categories CRUD
│   ├── chart.py              # /chart
│   ├── export.py             # /export
│   ├── income.py             # /income, /incomes
│   ├── payment.py            # /payments + напоминания
│   ├── balance.py            # /balance
│   ├── budget.py             # /budget (PDF)
│   ├── correction.py         # /correct (редактирование записей)
│   ├── timezone.py           # /timezone
│   └── currency.py           # /currency
├── keyboards/
│   ├── common.py             # Клавиатуры подтверждения
│   ├── category.py           # Клавиатуры категорий
│   ├── chart.py              # Клавиатуры периодов/типов графиков
│   ├── income.py             # Клавиатуры доходов
│   ├── payment.py            # Клавиатуры платежей
│   └── timezone.py           # Клавиатуры часовых поясов
├── .env.example
├── requirements.txt
├── Dockerfile
└── docker-compose.yaml
```

## Участие в разработке

Вклад приветствуется! Смело создавайте issues или pull requests.

## Лицензия

MIT License - свободно используйте проект в личных или коммерческих целях.

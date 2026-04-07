# 📊 Finance Tracker Bot

[English](#english) | [Русский](#русский)

---

## English

Telegram bot for tracking expenses with AI-powered categorization and visualization.

## Features

- ✍️ **Easy expense tracking** - Just send a message like "500 rubles for coffee"
- 🎤 **Voice input** - Send voice messages and the bot will transcribe them using a local transcription service
- 🤖 **AI categorization** - Automatically categorizes expenses using Ollama
- 📊 **Statistics** - Daily, weekly, monthly reports with detailed breakdowns
- 📈 **Charts** - Bar charts, line graphs, and pie charts for visual analysis
- 📄 **PDF Export** - Export all expenses to a beautifully formatted PDF report
- 🏷️ **Custom categories** - Add, edit, or delete expense categories
- 📅 **Flexible time periods** - View expenses for any time range

## Commands

| Command | Description |
|---------|-------------|
| `/start` | Start the bot and see available commands |
| `/today` | View today's expenses grouped by category |
| `/week` | View this week's expenses with daily breakdown |
| `/month` | View this month's expenses with weekly breakdown |
| `/category <name>` | View expenses for a specific category |
| `/stats` | Category statistics for the current month |
| `/chart` | Generate charts (bar, line, pie) |
| `/export` | Export all expenses to PDF |
| `/categories` | Manage your categories |
| `/help` | Show help message |

## Requirements

- Python 3.11+
- Docker and Docker Compose
- Ollama instance with `qwen3.5:9b` model (or compatible)
- **Transcription service** (optional) - a local network service for voice-to-text transcription. The service URL is configured via `TRANSCRIPTION_SERVICE_URL` in `.env`. If not configured, voice input will be disabled.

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
   USER_IDS=123456789,987654321  # Optional: restrict access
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
│  Telegram   │────▶│   aiogram    │────▶│  SQLAlchemy  │
│     Bot     │     │   (async)    │     │   (async)   │
└─────────────┘     └──────────────┘     └─────────────┘
       │                    │
       │ voice              │ text
       ▼                    ▼
┌──────────────┐     ┌──────────────┐
│ Transcription│     │  Ollama AI   │
│  Service     │     │  (Categorize)│
│ (local net)  │     └──────────────┘
└──────────────┘
```

## Technology Stack

- **Bot Framework**: aiogram 3.x (async Telegram bot framework)
- **Database**: SQLAlchemy 2.0 with aiosqlite (async SQLite)
- **AI**: Ollama with qwen3.5 model
- **Visualization**: matplotlib, reportlab
- **Async**: asyncio, aiohttp

## Project Structure

```
budget_bot/
├── bot.py                 # Main bot application
├── requirements.txt       # Python dependencies
├── .env                  # Environment configuration
├── docker-compose.yml    # Docker services
└── README.md            # This file
```

## Contributing

Contributions are welcome! Feel free to submit issues or pull requests.

## License

MIT License - feel free to use this project for personal or commercial purposes.

---

## Русский

Telegram бот для учета расходов с AI-категоризацией и визуализацией.

## Возможности

- ✍️ **Простой учет расходов** — просто отправьте сообщение типа "500 рублей на кофе"
- 🎤 **Голосовой ввод** — отправляйте голосовые сообщения, бот распознает их через локальный сервис транскрибации
- 🤖 **AI-категоризация** — автоматическая категоризация расходов через Ollama
- 📊 **Статистика** — ежедневные, еженедельные, ежемесячные отчеты
- 📈 **Графики** — гистограммы, линейные графики, круговые диаграммы
- 📄 **Экспорт в PDF** — экспорт всех расходов в красиво оформленный PDF
- 🏷️ **Кастомные категории** — добавляйте, редактируйте, удаляйте категории
- 📅 **Гибкие периоды** — просмотр расходов за любой период

## Команды

| Команда | Описание |
|---------|----------|
| `/start` | Запустить бота и увидеть доступные команды |
| `/today` | Расходы за сегодня по категориям |
| `/week` | Расходы за неделю с разбивкой по дням |
| `/month` | Расходы за месяц с разбивкой по неделям |
| `/category <имя>` | Расходы по конкретной категории |
| `/stats` | Статистика по категориям за месяц |
| `/chart` | Построить графики (гистограмма, линия, круговая) |
| `/export` | Экспортировать все расходы в PDF |
| `/categories` | Управление категориями |
| `/help` | Показать справку |

## Требования

- Python 3.11+
- Docker и Docker Compose
- Ollama с моделью `qwen3.5:9b` (или совместимая)
- **Сервис транскрибации** (опционально) — локальный сетевой сервис для распознавания речи. URL сервиса настраивается через переменную `TRANSCRIPTION_SERVICE_URL` в `.env`. Если не настроен, голосовой ввод будет недоступен.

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
│  Telegram   │────▶│   aiogram    │────▶│  SQLAlchemy  │
│     Bot     │     │   (async)    │     │   (async)   │
└─────────────┘     └──────────────┘     └─────────────┘
       │                    │
       │ голос              │ текст
       ▼                    ▼
┌──────────────┐     ┌──────────────┐
│Транскрибация │     │  Ollama AI   │
│  Сервис      │     │(Категоризация)│
│ (лок. сеть)  │     └──────────────┘
└──────────────┘
```

## Технологии

- **Фреймворк бота**: aiogram 3.x (async Telegram)
- **База данных**: SQLAlchemy 2.0 с aiosqlite (async SQLite)
- **AI**: Ollama с моделью qwen3.5
- **Визуализация**: matplotlib, reportlab
- **Асинхронность**: asyncio, aiohttp

## Структура проекта

```
budget_bot/
├── bot.py                 # Основной файл бота
├── requirements.txt       # Python зависимости
├── .env                  # Конфигурация
├── docker-compose.yml    # Docker сервисы
└── README.md            # Этот файл
```

## Участие в разработке

Вклад приветствуется! Смело создавайте issues или pull requests.

## Лицензия

MIT License - свободно используйте проект в личных или коммерческих целях.

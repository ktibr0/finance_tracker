# Budget Bot — Project Reference

## Architecture

Modular aiogram 3 bot for expense/income tracking with AI categorization via Ollama.

```
budget_bot/
├── bot.py                    # Thin entry point (~60 lines)
├── config.py                 # Settings (Pydantic, .env)
├── states.py                 # All FSM classes
├── middlewares.py             # Auth middleware
├── db/
│   ├── models.py             # SQLAlchemy: User, Expense, Category, ScheduledPayment, Income
│   ├── engine.py             # engine, async_session_maker, init_database()
│   └── migrations.py         # ALTER TABLE for new columns/tables (inspects existing schema)
├── services/
│   ├── ai.py                 # AIProcessor — Ollama expense extraction
│   ├── transcription.py      # TranscriptionService — voice-to-text via external API
│   ├── charts.py             # ChartService — matplotlib (bar, pie, line)
│   ├── export.py             # ExportService — ReportLab PDF generation
│   ├── timezone.py           # TimezoneManager — per-user timezone (zoneinfo)
│   └── scheduler.py          # SchedulerService — APScheduler, payment reminders every minute
├── managers/
│   ├── user.py               # get_or_create_user()
│   ├── expense.py            # ExpenseManager (CRUD, stats)
│   ├── category.py           # CategoryManager (CRUD, defaults)
│   ├── income.py             # IncomeManager (CRUD, stats by source)
│   └── scheduled_payment.py  # ScheduledPaymentManager (CRUD, advance_next_date)
├── handlers/
│   ├── __init__.py           # register_all_handlers() — router registration order matters!
│   ├── base.py               # /start, /help
│   ├── expense.py            # /today, /week, /month, /category, /stats + expense FSM callbacks
│   ├── category.py           # /categories + CRUD callbacks
│   ├── chart.py              # /chart + period/type callbacks
│   ├── export.py             # /export
│   ├── income.py             # /income (FSM), /incomes (list)
│   ├── payment.py            # /payments (FSM) + record_payment callback from reminders
│   └── timezone.py           # /timezone (UTC offset → city selection)
├── keyboards/
│   ├── common.py             # Confirmation keyboards
│   ├── category.py           # Category management keyboards
│   ├── chart.py              # Chart period/type keyboards
│   ├── income.py             # Income source, confirmation, list keyboards
│   ├── payment.py            # Payment period, management, reminder keyboards
│   └── timezone.py           # UTC offset, city selection keyboards
├── .env.example
├── requirements.txt          # + apscheduler~=3.10
├── Dockerfile
└── docker-compose.yaml
```

## Router Registration Order (CRITICAL)

In `handlers/__init__.py`, routers are registered in this order:
1. `base_router` — /start, /help
2. `expense_router` — /today, /week, /month, /category, /stats (commands only, NO generic text)
3. `category_router` — /categories
4. `chart_router` — /chart
5. `export_router` — /export
6. `income_router` — /income, /incomes
7. `payment_router` — /payments
8. `timezone_router` — /timezone
9. **`expense_fallback_router` (LAST)** — generic text handler + voice handler

The fallback router MUST be last. If generic text handler is registered before FSM-based routers, it intercepts user input during /payments, /income, /timezone flows and processes it as an expense instead.

## Service Injection

Handlers that need external services receive them via `set_services()` called from `handlers/__init__.py`:
- `handlers/expense.py` → `set_services(ai_processor, transcription_service, bot)`
- `handlers/chart.py` → `set_services(chart_service, bot)`
- `handlers/export.py` → `set_services(export_service, bot)`

## Database Migrations

`db/migrations.py` runs after `init_database()`. It:
- Creates `scheduled_payments` and `incomes` tables if missing
- Adds `timezone` column to `users` if missing
- Adds missing columns to existing tables (e.g., `incomes.source` if table was created without it)

This handles both fresh installs and upgrades from the old monolithic bot.

## Bugs Fixed During Refactoring

1. **Duplicate service initialization** (lines 967-972 and 979-982 in old bot.py) — second init shadowed the first
2. **Missing `Command` import** in `handlers/chart.py` and `handlers/export.py`
3. **Generic text handler intercepting FSM input** — text handler in expense_router caught messages meant for /payments, /income, etc. Fixed by moving to separate `fallback_router` registered last
4. **Missing columns in existing tables** — migration now adds columns to existing tables, not just creates new ones

## Current Status

### Working
- All original commands: /start, /help, /today, /week, /month, /category, /stats, /categories, /chart, /export
- Text expense input (AI categorization via Ollama)
- Voice message expense input (transcription + AI)
- Expense confirmation flow (save / change category)

### Implemented, Needs Testing
- `/income` — add income (amount → source → description → confirm)
- `/incomes` — list incomes for month
- `/payments` — manage scheduled payments (amount → description → date → category → period → confirm)
- `/timezone` — set user timezone (UTC offset → city)
- Payment reminder scheduler (APScheduler, runs every minute, sends inline button "Записать расход")
- `record_payment_{id}` callback — creates Expense from ScheduledPayment data
- Recurring payment advancement (daily/weekly/monthly/yearly)

### Known Issues / TODO
- Scheduler reminder logic uses UTC for "9:00 AM check" — should use per-user timezone (timezone_manager exists but scheduler.py uses simple `datetime.utcnow()` comparison)
- The `/payments` category selection uses `category_` callback data which conflicts with `ExpenseStates.correcting_expense` handler in expense.py — need to verify this doesn't cause issues when user is in PaymentStates
- Income deletion from list (`/incomes`) — delete_income callback exists but no UI to trigger it (no inline keyboard on the list)
- No `/balance` or income-vs-expense comparison command

## Environment

- Python 3.11, Docker (python:3.11-slim)
- SQLite (async via aiosqlite)
- AI: Ollama (qwen3.5:9b) on local network
- Transcription: external HTTP API on local network

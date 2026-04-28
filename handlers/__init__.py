"""Handler registration — register all routers with the dispatcher."""

import logging

from aiogram import Bot, Dispatcher

from services.ai import AIProcessor
from services.transcription import TranscriptionService
from services.charts import ChartService
from services.export import ExportService

from handlers.base import router as base_router
from handlers.expense import router as expense_router, fallback_router as expense_fallback_router, set_services as set_expense_services
from handlers.category import router as category_router
from handlers.chart import router as chart_router, set_services as set_chart_services
from handlers.export import router as export_router, set_services as set_export_services
from handlers.income import router as income_router
from handlers.payment import router as payment_router
from handlers.timezone import router as timezone_router
from handlers.currency import router as currency_router
from handlers.balance import router as balance_router
from handlers.budget import router as budget_router, set_services as set_budget_services
from handlers.correction import router as correction_router

logger = logging.getLogger(__name__)


def register_all_handlers(
    dp: Dispatcher,
    ai_processor: AIProcessor,
    transcription_service: TranscriptionService,
    chart_service: ChartService,
    export_service: ExportService,
    bot: Bot
) -> None:
    """Register all handler routers and inject services."""
    # Inject services into handlers that need them
    set_expense_services(ai_processor, transcription_service, bot)
    set_chart_services(chart_service, bot)
    set_export_services(export_service, bot)
    set_budget_services(export_service, bot)

    # Register command/state routers first
    dp.include_router(base_router)
    dp.include_router(expense_router)
    dp.include_router(category_router)
    dp.include_router(chart_router)
    dp.include_router(export_router)
    dp.include_router(income_router)
    dp.include_router(payment_router)
    dp.include_router(timezone_router)
    dp.include_router(currency_router)
    dp.include_router(balance_router)
    dp.include_router(budget_router)
    dp.include_router(correction_router)

    # Fallback router LAST — generic text/voice handlers that must not
    # intercept messages meant for FSM-based flows (payments, income, etc.)
    dp.include_router(expense_fallback_router)

    logger.info("All handlers registered")

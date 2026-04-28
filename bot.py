"""
Telegram Expense Tracking Bot
Tracks expenses via text and voice messages with AI-powered classification.
Thin entry point — all logic is in modular packages.
"""

import asyncio
import logging
import os

from aiogram import Bot, Dispatcher

from config import settings
from db.engine import init_database
from db.migrations import run_migrations
from middlewares import auth_middleware
from handlers import register_all_handlers
from services.ai import AIProcessor
from services.transcription import TranscriptionService
from services.charts import ChartService
from services.export import ExportService
from services.scheduler import SchedulerService

# Configure logging
logging.basicConfig(
    level=settings.LOG_LEVEL,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


async def main() -> None:
    """Main entry point for the bot."""
    # Initialize database
    await init_database()
    await run_migrations()

    # Initialize bot and dispatcher
    bot = Bot(token=settings.TELEGRAM_BOT_TOKEN)
    dp = Dispatcher()

    # Initialize services
    ai_processor = AIProcessor(settings.OLLAMA_BASE_URL, settings.OLLAMA_MODEL)
    transcription_service = TranscriptionService(settings.TRANSCRIPTION_SERVICE_URL)
    chart_service = ChartService()
    export_service = ExportService()

    # Register middleware
    dp.message.middleware(auth_middleware)
    dp.callback_query.middleware(auth_middleware)

    # Register all handlers
    register_all_handlers(
        dp, ai_processor, transcription_service,
        chart_service, export_service, bot
    )

    # Start scheduler for payment reminders
    scheduler = SchedulerService(bot)
    scheduler.start()

    # Get bot info
    bot_info = await bot.get_me()
    logger.info(f"Bot started: @{bot_info.username}")

    # Notify allowed users that bot is running
    for user_id in settings.allowed_user_ids:
        try:
            await bot.send_message(
                user_id,
                f"🟢 Бот @{bot_info.username} запущен!\n\n"
                "Команды: /help /budget "
                "/income /currency /payments /balance /timezone /categories"
            )
            logger.info(f"Startup notification sent to user {user_id}")
        except Exception as e:
            logger.warning(f"Could not send startup notification to {user_id}: {e}")

    # Start polling
    await dp.start_polling(bot)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Bot stopped by user")
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)

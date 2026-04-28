"""Budget report handler: /budget command — monthly plan/fact grid PDF."""

import logging
import os

from aiogram import Bot, Router, types
from aiogram.filters import Command
from aiogram.types import FSInputFile

from db.engine import async_session_maker
from managers.user import get_or_create_user
from services.export import ExportService
from services.timezone import timezone_manager
from services.currency import currency_manager

logger = logging.getLogger(__name__)

router = Router()

_export_service: ExportService = None
_bot: Bot = None


def set_services(export_service: ExportService, bot: Bot):
    global _export_service, _bot
    _export_service = export_service
    _bot = bot


@router.message(Command("budget"))
async def cmd_budget(message: types.Message) -> None:
    """Handle /budget command — generate monthly budget grid PDF."""
    status_msg = await message.answer("⏳ Генерирую бюджетный отчёт...")

    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, message.from_user.id,
            message.from_user.username, message.from_user.first_name,
        )
        c = await currency_manager.get_currency_symbol_for_user(session, message.from_user.id)
        user_now = await timezone_manager.get_now_for_user(
            session, message.from_user.id,
        )
        today = user_now.date()

    file_path = None
    try:
        file_path = await _export_service.generate_budget_report(
            user_id=user.id,
            username=message.from_user.username,
            today=today,
            currency=c,
        )

        if file_path and os.path.exists(file_path):
            document = FSInputFile(file_path)
            month_genitive = {
                1: 'январе', 2: 'феврале', 3: 'марте', 4: 'апреле',
                5: 'мае', 6: 'июне', 7: 'июле', 8: 'августе',
                9: 'сентябре', 10: 'октябре', 11: 'ноябре', 12: 'декабре',
            }
            caption = (
                f"📊 Бюджет на {month_genitive[today.month]} {today.year}"
            )
            await _bot.send_document(
                message.chat.id, document, caption=caption,
            )
            await status_msg.delete()
        else:
            await status_msg.edit_text(
                "📭 Нет данных для бюджетного отчёта за текущий месяц."
            )
    except Exception as e:
        logger.error(f"Error generating budget report: {e}", exc_info=True)
        await status_msg.edit_text("❌ Произошла ошибка при генерации отчёта.")
    finally:
        if file_path and os.path.exists(file_path):
            try:
                os.remove(file_path)
            except OSError:
                pass

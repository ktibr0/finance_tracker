"""Export handler: /export command."""

import logging
import os

from aiogram import Bot, Router, types
from aiogram.filters import Command
from aiogram.types import FSInputFile
from sqlalchemy import select

from db.engine import async_session_maker
from db.models import Expense, Income
from managers.user import get_or_create_user
from services.currency import currency_manager
from services.export import ExportService

logger = logging.getLogger(__name__)

router = Router()

_export_service: ExportService = None
_bot: Bot = None


def set_services(export_service: ExportService, bot: Bot):
    global _export_service, _bot
    _export_service = export_service
    _bot = bot


@router.message(Command("export"))
async def cmd_export(message: types.Message) -> None:
    """Handle /export command."""
    status_msg = await message.answer("⏳ Генерирую PDF отчет...")

    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, message.from_user.id,
            message.from_user.username, message.from_user.first_name
        )
        c = await currency_manager.get_currency_symbol_for_user(session, message.from_user.id)
        result = await session.execute(
            select(Expense).where(
                Expense.user_id == user.id
            ).order_by(Expense.created_at)
        )
        expenses = list(result.scalars().all())

        result = await session.execute(
            select(Income).where(
                Income.user_id == user.id
            ).order_by(Income.created_at)
        )
        incomes = list(result.scalars().all())

    if not expenses and not incomes:
        await status_msg.edit_text("📭 У вас пока нет данных для экспорта.")
        return

    file_path = None
    try:
        file_path = await _export_service.generate_pdf_report(
            expenses, message.from_user.username, incomes=incomes, currency=c
        )

        if file_path and os.path.exists(file_path):
            document = FSInputFile(file_path)
            expense_total = sum(e.amount for e in expenses)
            income_total = sum(i.amount for i in incomes)
            balance = income_total - expense_total
            balance_sign = "+" if balance >= 0 else ""
            caption = (
                f"📊 Отчет о расходах и доходах\n\n"
                f"📉 Расходы: {len(expenses)} записей — {expense_total:.2f} {c}\n"
                f"📈 Доходы: {len(incomes)} записей — {income_total:.2f} {c}\n"
                f"💵 Баланс: {balance_sign}{balance:.2f} {c}"
            )
            await _bot.send_document(
                message.chat.id, document,
                caption=caption
            )
            await status_msg.delete()
        else:
            await status_msg.edit_text("❌ Не удалось сгенерировать PDF.")
    except Exception as e:
        logger.error(f"Error exporting to PDF: {e}")
        await status_msg.edit_text("❌ Произошла ошибка при экспорте.")
    finally:
        if file_path and os.path.exists(file_path):
            try:
                os.remove(file_path)
            except:
                pass

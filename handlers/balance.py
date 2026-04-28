"""Balance handler: /balance command."""

import logging
from datetime import datetime
from html import escape as html_escape

from aiogram import Router, types
from aiogram.filters import Command

from db.engine import async_session_maker
from managers.user import get_or_create_user
from managers.income import income_manager
from managers.expense import expense_manager
from services.currency import currency_manager

logger = logging.getLogger(__name__)

router = Router()


@router.message(Command("balance"))
async def cmd_balance(message: types.Message) -> None:
    """Handle /balance command — show income vs expense balance for current month."""
    async with async_session_maker() as session:
        user = await get_or_create_user(session, message.from_user.id)
        c = await currency_manager.get_currency_symbol_for_user(session, message.from_user.id)
        month_start = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)

        income_total = await income_manager.get_total_income(session, user.id, month_start)
        income_stats = await income_manager.get_income_stats(session, user.id, month_start)
        expense_stats = await expense_manager.get_category_stats(session, user.id, month_start)
        expense_total = sum(s['total'] for s in expense_stats)

    balance = income_total - expense_total
    balance_sign = "+" if balance >= 0 else ""

    lines = [
        "💰 <b>Баланс за текущий месяц</b>",
        "",
        f"📈 <b>Доходы:</b> {income_total:.0f} {c}",
    ]
    for s in income_stats:
        lines.append(f"  • {html_escape(s['source'])}: {s['total']:.0f} {c}")

    lines.append("")
    lines.append(f"📉 <b>Расходы:</b> {expense_total:.0f} {c}")
    for s in expense_stats:
        lines.append(f"  • {html_escape(s['category'])}: {s['total']:.0f} {c}")

    lines.append("")
    lines.append(f"💵 <b>Баланс:</b> {balance_sign}{balance:.0f} {c}")

    await message.answer("\n".join(lines), parse_mode="HTML")

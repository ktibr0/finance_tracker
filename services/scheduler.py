"""Scheduler service using APScheduler for payment reminders."""

import logging
from datetime import datetime, date

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from aiogram import Bot

from db.engine import async_session_maker
from db.models import ScheduledPayment, User
from managers.scheduled_payment import scheduled_payment_manager
from managers.expense import expense_manager
from managers.income import income_manager
from services.timezone import timezone_manager
from services.currency import currency_manager
from keyboards.payment import get_reminder_keyboard

logger = logging.getLogger(__name__)


class SchedulerService:
    """Background scheduler for payment reminders."""

    def __init__(self, bot: Bot):
        self.scheduler = AsyncIOScheduler()
        self.bot = bot

    async def check_and_send_reminders(self):
        """Check for due payments and send reminders."""
        async with async_session_maker() as session:
            from sqlalchemy import select

            # Get all due payments
            payments = await scheduled_payment_manager.get_payments_due_now(session)

            for payment in payments:
                try:
                    # Get user info
                    result = await session.execute(
                        select(User).where(User.id == payment.user_id)
                    )
                    user = result.scalar_one_or_none()
                    if not user:
                        continue

                    c = await currency_manager.get_currency_symbol_for_user(session, user.telegram_id)

                    # Check if already reminded today
                    if payment.last_reminded_at:
                        reminded_date = payment.last_reminded_at.date()
                        if reminded_date == date.today():
                            continue

                    # Send reminder
                    period_text = {
                        'daily': 'ежедневный',
                        'weekly': 'еженедельный',
                        'monthly': 'ежемесячный',
                        'yearly': 'ежегодный',
                        None: 'разовый'
                    }.get(payment.period, payment.period or 'разовый')

                    is_income = getattr(payment, 'payment_type', 'expense') == 'income'
                    noun = "поступлении" if is_income else "платеже"
                    action = "записать доход" if is_income else "записать расход"
                    amount_str = f"<b>+{payment.amount:.0f} {c}</b>" if is_income else f"-{payment.amount:.0f} {c}"

                    text = (
                        f"🔔 <b>Напоминание о {noun}!</b>\n\n"
                        f"💰 Сумма: {amount_str}\n"
                        f"📝 Описание: {payment.description}\n"
                    )
                    if payment.category:
                        text += f"🏷️ Категория: {payment.category}\n"
                    text += f"🔄 Тип: {period_text}\n\n"
                    text += f"Нажмите кнопку ниже, чтобы {action}:"

                    await self.bot.send_message(
                        user.telegram_id,
                        text,
                        parse_mode="HTML",
                        reply_markup=get_reminder_keyboard(payment.id, is_income=is_income)
                    )

                    # Mark as reminded
                    await scheduled_payment_manager.mark_reminded(session, payment.id)

                    # For recurring payments, advance the next date
                    if payment.period:
                        await scheduled_payment_manager.advance_next_date(session, payment.id)

                except Exception as e:
                    logger.error(f"Error sending reminder for payment {payment.id}: {e}")

    def start(self):
        """Start the scheduler."""
        self.scheduler.add_job(
            self.check_and_send_reminders,
            'cron',
            minute='*',
            id='payment_reminders',
            replace_existing=True
        )
        self.scheduler.start()
        logger.info("Scheduler started — checking for due scheduled operations every minute")

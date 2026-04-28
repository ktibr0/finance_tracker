"""Chart generation handlers: /chart and chart callbacks."""

import logging
import os
from datetime import datetime, timedelta

from aiogram import Bot, Router, F, types
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import FSInputFile, InlineKeyboardMarkup

from db.engine import async_session_maker
from managers.user import get_or_create_user
from managers.expense import expense_manager
from managers.category import category_manager
from services.charts import ChartService
from services.currency import currency_manager
from keyboards.chart import get_chart_period_keyboard, get_chart_type_keyboard
from states import ChartStates

logger = logging.getLogger(__name__)

router = Router()

_chart_service: ChartService = None
_bot: Bot = None


def set_services(chart_service: ChartService, bot: Bot):
    global _chart_service, _bot
    _chart_service = chart_service
    _bot = bot


@router.message(Command("chart"))
async def cmd_chart(message: types.Message, state: FSMContext) -> None:
    """Handle /chart command."""
    await message.answer(
        "📊 <b>Генерация графиков</b>\n\nВыберите период для анализа:",
        parse_mode="HTML",
        reply_markup=get_chart_period_keyboard()
    )
    await state.set_state(ChartStates.selecting_period)


@router.callback_query(F.data == "chart_cancel")
async def chart_cancel(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle chart cancellation."""
    await callback.message.edit_text("❌ Генерация графика отменена.", reply_markup=InlineKeyboardMarkup(inline_keyboard=[]))
    await state.clear()
    await callback.answer()


@router.callback_query(F.data.startswith("chart_period_"), ChartStates.selecting_period)
async def chart_select_period(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle chart period selection."""
    period = callback.data.replace("chart_period_", "")
    await state.update_data(chart_period=period)
    await callback.message.edit_text(
        f"📊 <b>Период: {period == 'week' and 'Неделя' or 'Месяц'}</b>\n\nВыберите тип графика:",
        parse_mode="HTML",
        reply_markup=get_chart_type_keyboard()
    )
    await state.set_state(ChartStates.selecting_type)
    await callback.answer()


@router.callback_query(F.data == "chart_back_period", ChartStates.selecting_type)
async def chart_back_period(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle return to period selection."""
    await callback.message.edit_text(
        "📊 <b>Генерация графиков</b>\n\nВыберите период для анализа:",
        parse_mode="HTML",
        reply_markup=get_chart_period_keyboard()
    )
    await state.set_state(ChartStates.selecting_period)
    await callback.answer()


@router.callback_query(F.data.startswith("chart_type_"), ChartStates.selecting_type)
async def chart_generate(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle chart type selection and generate the chart."""
    chart_type = callback.data.replace("chart_type_", "")
    data = await state.get_data()
    period = data.get('chart_period', 'week')

    await callback.answer("⏳ Генерирую график...")

    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, callback.from_user.id,
            callback.from_user.username, callback.from_user.first_name
        )
        c = await currency_manager.get_currency_symbol_for_user(session, callback.from_user.id)
        categories = await category_manager.get_user_categories(session, user.id)

        if period == 'week':
            week_start = datetime.utcnow() - timedelta(days=datetime.utcnow().weekday())
            week_start = week_start.replace(hour=0, minute=0, second=0, microsecond=0)
            expenses = await expense_manager.get_expenses_by_period(session, user.id, week_start)
        else:
            month_start = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            expenses = await expense_manager.get_expenses_by_period(session, user.id, month_start)

    if not expenses:
        await callback.message.edit_text(
            f"📭 За {'этот период' if period == 'week' else 'этот месяц'} расходов нет.",
            reply_markup=None
        )
        await state.clear()
        return

    file_path = None
    try:
        if chart_type == 'bar':
            file_path = await _chart_service.generate_stacked_bar_chart(expenses, period, categories, currency=c)
        elif chart_type == 'line':
            file_path = await _chart_service.generate_line_chart(expenses, currency=c)
        elif chart_type == 'pie':
            file_path = await _chart_service.generate_pie_chart(expenses, categories, currency=c)

        if file_path and os.path.exists(file_path):
            photo = FSInputFile(file_path)
            await _bot.send_photo(
                callback.message.chat.id, photo,
                caption=f"📊 График: {chart_type == 'bar' and 'Гистограмма' or chart_type == 'line' and 'Динамика' or 'Распределение'}"
            )
            await callback.message.delete()
        else:
            await callback.message.edit_text("❌ Не удалось сгенерировать график.", reply_markup=None)
    except Exception as e:
        logger.error(f"Error generating chart: {e}")
        await callback.message.edit_text("❌ Произошла ошибка при генерации графика.", reply_markup=None)
    finally:
        if file_path and os.path.exists(file_path):
            try:
                os.remove(file_path)
            except:
                pass

    await state.clear()

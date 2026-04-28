"""Income handlers: /income, /incomes commands and callbacks."""

import logging
from datetime import datetime
from html import escape as html_escape

from aiogram import Router, F, types
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import InlineKeyboardMarkup

from db.engine import async_session_maker
from managers.user import get_or_create_user
from managers.income import income_manager, DEFAULT_INCOME_SOURCES
from services.currency import currency_manager
from keyboards.income import (
    get_income_source_keyboard, get_income_confirmation_keyboard,
    get_income_list_keyboard
)
from states import IncomeStates

logger = logging.getLogger(__name__)

router = Router()


@router.message(Command("income"))
async def cmd_income(message: types.Message, state: FSMContext) -> None:
    """Handle /income command - start income entry flow."""
    async with async_session_maker() as session:
        await get_or_create_user(session, message.from_user.id)
        c = await currency_manager.get_currency_symbol_for_user(session, message.from_user.id)
    await state.update_data(currency_symbol=c)

    await message.answer(
        "💰 <b>Добавление дохода</b>\n\n"
        "Введите сумму дохода:",
        parse_mode="HTML"
    )
    await state.set_state(IncomeStates.entering_amount)


@router.message(IncomeStates.entering_amount)
async def income_enter_amount(message: types.Message, state: FSMContext) -> None:
    """Handle income amount input."""
    try:
        amount = float(message.text.strip().replace(',', '.').replace(' ', ''))
        if amount <= 0:
            raise ValueError("Amount must be positive")
    except (ValueError, TypeError):
        await message.answer("❌ Введите корректную сумму (число). Например: 50000")
        return

    await state.update_data(amount=amount)
    data = await state.get_data()
    c = data.get('currency_symbol', '₽')
    await message.answer(
        f"💰 Сумма: {amount:.0f} {c}\n\n"
        "Выберите источник дохода:",
        parse_mode="HTML",
        reply_markup=get_income_source_keyboard()
    )
    await state.set_state(IncomeStates.selecting_source)


@router.callback_query(F.data.startswith("income_source_"), IncomeStates.selecting_source)
async def income_select_source(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle income source selection."""
    source = callback.data.replace("income_source_", "")
    await state.update_data(source=source)
    data = await state.get_data()
    c = data.get('currency_symbol', '₽')
    await callback.message.edit_text(
        f"💰 <b>Добавление дохода</b>\n\n"
        f"Сумма: {data['amount']:.0f} {c}\n"
        f"Источник: {html_escape(source)}\n\n"
        f"Введите описание (или отправьте '-' чтобы пропустить):",
        parse_mode="HTML"
    )
    await state.set_state(IncomeStates.entering_description)
    await callback.answer()


@router.message(IncomeStates.entering_description)
async def income_enter_description(message: types.Message, state: FSMContext) -> None:
    """Handle income description input and show confirmation."""
    data = await state.get_data()
    description = message.text.strip()
    if description == '-':
        description = None

    await state.update_data(description=description)

    c = data.get('currency_symbol', '₽')
    text = (
        f"💰 <b>Подтвердите доход:</b>\n\n"
        f"💵 Сумма: {data['amount']:.0f} {c}\n"
        f"📂 Источник: {html_escape(data['source'])}\n"
    )
    if description:
        text += f"📝 Описание: {html_escape(description)}\n"

    await message.answer(text, parse_mode="HTML", reply_markup=get_income_confirmation_keyboard())
    await state.set_state(IncomeStates.confirming)


@router.callback_query(F.data == "income_save", IncomeStates.confirming)
async def income_save(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Save the income record."""
    data = await state.get_data()

    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, callback.from_user.id,
            callback.from_user.username, callback.from_user.first_name
        )
        c = await currency_manager.get_currency_symbol_for_user(session, callback.from_user.id)
        income = await income_manager.add_income(
            session, user.id, data['amount'],
            data['source'], data.get('description')
        )

    c = data.get('currency_symbol', c)
    text = (
        f"✅ <b>Доход сохранен!</b>\n\n"
        f"💵 Сумма: {income.amount:.0f} {c}\n"
        f"📂 Источник: {html_escape(income.source)}\n"
    )
    if income.description:
        text += f"📝 Описание: {html_escape(income.description)}\n"

    await callback.message.edit_text(text, parse_mode="HTML")
    await state.clear()
    await callback.answer()


@router.callback_query(F.data == "income_cancel")
async def income_cancel(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Cancel income entry."""
    await callback.message.edit_text("❌ Добавление дохода отменено.", reply_markup=InlineKeyboardMarkup(inline_keyboard=[]))
    await state.clear()
    await callback.answer()


@router.message(Command("incomes"))
async def cmd_incomes(message: types.Message) -> None:
    """Handle /incomes command - show incomes for current month."""
    async with async_session_maker() as session:
        user = await get_or_create_user(session, message.from_user.id)
        c = await currency_manager.get_currency_symbol_for_user(session, message.from_user.id)
        month_start = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        incomes = await income_manager.get_incomes_by_period(session, user.id, month_start)
        total = await income_manager.get_total_income(session, user.id, month_start)

    if not incomes:
        await message.answer("📭 За этот месяц доходов нет.")
        return

    response = (
        f"💰 <b>Доходы за месяц</b>\n"
        f"💵 Всего: {total:.0f} {c}\n\n"
    )

    for income in incomes:
        date_str = income.created_at.strftime('%d.%m')
        desc = f" — {html_escape(income.description)}" if income.description else ""
        response += f"• {date_str} — {income.amount:.0f} {c} — {html_escape(income.source)}{desc}\n"

    await message.answer(response.strip(), parse_mode="HTML")


@router.callback_query(F.data.startswith("delete_income_"))
async def delete_income(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle income deletion."""
    income_id = int(callback.data.replace("delete_income_", ""))

    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, callback.from_user.id,
            callback.from_user.username, callback.from_user.first_name
        )
        deleted = await income_manager.delete_income(session, income_id, user.id)

    if deleted:
        await callback.message.edit_text("✅ Доход удален.")
    else:
        await callback.message.edit_text("❌ Не удалось удалить доход.")
    await callback.answer()

"""Correction handlers: /correct command for editing expenses and incomes."""

import logging
from datetime import datetime
from html import escape as html_escape

from aiogram import Router, F, types
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import InlineKeyboardMarkup

from db.engine import async_session_maker
from managers.user import get_or_create_user
from managers.expense import expense_manager
from managers.income import income_manager
from managers.category import category_manager
from services.currency import currency_manager
from managers.income import DEFAULT_INCOME_SOURCES
from keyboards.correction import (
    get_correction_type_keyboard,
    get_month_keyboard,
    get_date_keyboard,
    get_item_list_keyboard,
    get_correction_field_keyboard,
    get_correction_confirmation_keyboard,
)
from states import CorrectStates

logger = logging.getLogger(__name__)

router = Router()


def _build_category_keyboard(categories: list, prefix: str = "corr_cat_") -> types.InlineKeyboardMarkup:
    """Build category selection keyboard with custom callback prefix."""
    buttons = []
    row = []
    for i, cat in enumerate(categories):
        row.append(types.InlineKeyboardButton(text=cat, callback_data=f"{prefix}{cat}"))
        if len(row) == 2 or i == len(categories) - 1:
            buttons.append(row)
            row = []
    buttons.append([types.InlineKeyboardButton(text="❌ Отмена", callback_data="corr_cancel")])
    return types.InlineKeyboardMarkup(inline_keyboard=buttons)


def _build_source_keyboard(prefix: str = "corr_src_") -> types.InlineKeyboardMarkup:
    """Build income source selection keyboard with custom callback prefix."""
    buttons = []
    row = []
    for i, source in enumerate(DEFAULT_INCOME_SOURCES):
        row.append(types.InlineKeyboardButton(text=source, callback_data=f"{prefix}{source}"))
        if len(row) == 2 or i == len(DEFAULT_INCOME_SOURCES) - 1:
            buttons.append(row)
            row = []
    buttons.append([types.InlineKeyboardButton(text="❌ Отмена", callback_data="corr_cancel")])
    return types.InlineKeyboardMarkup(inline_keyboard=buttons)


@router.message(Command("correct"))
async def cmd_correct(message: types.Message, state: FSMContext) -> None:
    """Handle /correct command — show type selection."""
    await state.clear()
    await message.answer(
        "✏️ <b>Корректировка записей</b>\n\n"
        "Выберите тип записей для редактирования:",
        parse_mode="HTML",
        reply_markup=get_correction_type_keyboard()
    )
    await state.set_state(CorrectStates.selecting_type)


# --- Step 1: Type selection ---

@router.callback_query(F.data == "corr_type_expense", CorrectStates.selecting_type)
async def correct_select_expense(callback: types.CallbackQuery, state: FSMContext) -> None:
    """User selects 'Expenses' — show month picker."""
    await state.update_data(correction_type='expense')

    async with async_session_maker() as session:
        user = await get_or_create_user(session, callback.from_user.id)
        months = await expense_manager.get_months_with_expenses(session, user.id)

    if not months:
        await callback.message.edit_text(
            "❌ У вас пока нет записей расходов.",
            parse_mode="HTML"
        )
        await state.clear()
        await callback.answer()
        return

    await callback.message.edit_text(
        "📅 <b>Корректировка расходов</b>\n\n"
        "Выберите месяц:",
        parse_mode="HTML",
        reply_markup=get_month_keyboard(months)
    )
    await state.set_state(CorrectStates.selecting_month)
    await callback.answer()


@router.callback_query(F.data == "corr_type_income", CorrectStates.selecting_type)
async def correct_select_income(callback: types.CallbackQuery, state: FSMContext) -> None:
    """User selects 'Incomes' — show month picker."""
    await state.update_data(correction_type='income')

    async with async_session_maker() as session:
        user = await get_or_create_user(session, callback.from_user.id)
        months = await income_manager.get_months_with_incomes(session, user.id)

    if not months:
        await callback.message.edit_text(
            "❌ У вас пока нет записей доходов.",
            parse_mode="HTML"
        )
        await state.clear()
        await callback.answer()
        return

    await callback.message.edit_text(
        "📅 <b>Корректировка доходов</b>\n\n"
        "Выберите месяц:",
        parse_mode="HTML",
        reply_markup=get_month_keyboard(months)
    )
    await state.set_state(CorrectStates.selecting_month)
    await callback.answer()


# --- Step 2: Month selection ---

@router.callback_query(F.data.startswith("corr_month_"), CorrectStates.selecting_month)
async def correct_select_month(callback: types.CallbackQuery, state: FSMContext) -> None:
    """User selects month — show date buttons."""
    month_str = callback.data.replace("corr_month_", "")  # "YYYY-MM"
    await state.update_data(correction_month=month_str)

    year, month = month_str.split('-')
    data = await state.get_data()
    correction_type = data.get('correction_type')

    async with async_session_maker() as session:
        user = await get_or_create_user(session, callback.from_user.id)
        if correction_type == 'expense':
            dates = await expense_manager.get_dates_with_expenses(session, user.id, int(year), int(month))
        else:
            dates = await income_manager.get_dates_with_incomes(session, user.id, int(year), int(month))

    if not dates:
        await callback.message.edit_text(
            "❌ В этом месяце нет записей.",
            parse_mode="HTML",
            reply_markup=get_correction_type_keyboard()
        )
        await state.set_state(CorrectStates.selecting_type)
        await callback.answer()
        return

    await callback.message.edit_text(
        "📅 <b>Выберите дату:</b>",
        parse_mode="HTML",
        reply_markup=get_date_keyboard(dates)
    )
    await state.set_state(CorrectStates.selecting_date)
    await callback.answer()


# --- Step 3: Date selection ---

@router.callback_query(F.data.startswith("corr_date_"), CorrectStates.selecting_date)
async def correct_select_date(callback: types.CallbackQuery, state: FSMContext) -> None:
    """User selects date — show list of items."""
    date_str = callback.data.replace("corr_date_", "")  # "YYYY-MM-DD"
    await state.update_data(correction_date=date_str)

    date_obj = datetime.strptime(date_str, '%Y-%m-%d')
    data = await state.get_data()
    correction_type = data.get('correction_type')

    async with async_session_maker() as session:
        user = await get_or_create_user(session, callback.from_user.id)
        c = await currency_manager.get_currency_symbol_for_user(session, callback.from_user.id)

        if correction_type == 'expense':
            items_raw = await expense_manager.get_expenses_by_date(session, user.id, date_obj)
            item_type = 'exp'
            items = [
                {'id': e.id, 'amount': e.amount, 'description': e.description, 'extra': e.category}
                for e in items_raw
            ]
        else:
            items_raw = await income_manager.get_incomes_by_date(session, user.id, date_obj)
            item_type = 'inc'
            items = [
                {'id': inc.id, 'amount': inc.amount, 'description': inc.description or '', 'extra': inc.source}
                for inc in items_raw
            ]

    if not items:
        await callback.message.edit_text(
            "❌ В этот день нет записей.",
            parse_mode="HTML"
        )
        await callback.answer()
        return

    label = "расходов" if correction_type == 'expense' else "доходов"
    await callback.message.edit_text(
        f"📋 <b>Список {label} за {date_obj.strftime('%d.%m.%Y')}:</b>\n\n"
        f"Выберите запись для корректировки:",
        parse_mode="HTML",
        reply_markup=get_item_list_keyboard(items, item_type, c)
    )
    await state.update_data(correction_item_type=item_type)
    await state.set_state(CorrectStates.selecting_item)
    await callback.answer()


# --- Step 4: Item selection ---

@router.callback_query(F.data.startswith("corr_item_"), CorrectStates.selecting_item)
async def correct_select_item(callback: types.CallbackQuery, state: FSMContext) -> None:
    """User selects an item — show field selection."""
    parts = callback.data.replace("corr_item_", "").split("_", 1)
    item_type = parts[0]  # 'exp' or 'inc'
    item_id = int(parts[1])
    await state.update_data(correction_item_id=item_id, correction_item_type=item_type)

    data = await state.get_data()
    correction_type = data.get('correction_type')

    async with async_session_maker() as session:
        user = await get_or_create_user(session, callback.from_user.id)
        c = await currency_manager.get_currency_symbol_for_user(session, callback.from_user.id)

        if correction_type == 'expense':
            item = await expense_manager.get_expense_by_id(session, item_id, user.id)
        else:
            item = await income_manager.get_income_by_id(session, item_id, user.id)

    if not item:
        await callback.message.edit_text("❌ Запись не найдена.")
        await state.clear()
        await callback.answer()
        return

    # Build item info text
    if correction_type == 'expense':
        text = (
            f"📋 <b>Расход</b>\n\n"
            f"💰 Сумма: {item.amount:.0f} {c}\n"
            f"🏷️ Категория: {html_escape(item.category)}\n"
            f"📝 Описание: {html_escape(item.description)}\n"
            f"📅 Дата: {item.created_at.strftime('%d.%m.%Y')}\n\n"
            f"Что вы хотите изменить?"
        )
    else:
        desc = html_escape(item.description) if item.description else "—"
        text = (
            f"📋 <b>Доход</b>\n\n"
            f"💰 Сумма: {item.amount:.0f} {c}\n"
            f"🏷️ Источник: {html_escape(item.source)}\n"
            f"📝 Описание: {desc}\n"
            f"📅 Дата: {item.created_at.strftime('%d.%m.%Y')}\n\n"
            f"Что вы хотите изменить?"
        )

    # Store old values for confirmation
    old_values = {
        'amount': item.amount,
        'description': item.description,
        'created_at': item.created_at.isoformat(),
    }
    if correction_type == 'expense':
        old_values['category'] = item.category
    else:
        old_values['source'] = item.source

    await state.update_data(correction_old_values=old_values)
    await callback.message.edit_text(text, parse_mode="HTML",
                                     reply_markup=get_correction_field_keyboard(item_type))
    await state.set_state(CorrectStates.selecting_field)
    await callback.answer()


# --- Step 5: Field selection ---

@router.callback_query(F.data.startswith("corr_field_"), CorrectStates.selecting_field)
async def correct_select_field(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Route to appropriate input based on selected field."""
    field = callback.data.replace("corr_field_", "")
    await state.update_data(correction_field=field)

    data = await state.get_data()
    correction_type = data.get('correction_type')

    if field == 'category':
        # Show category keyboard for expenses
        async with async_session_maker() as session:
            user = await get_or_create_user(session, callback.from_user.id)
            categories = await category_manager.get_user_categories(session, user.id)

        await callback.message.edit_text(
            "🏷️ Выберите новую категорию:",
            reply_markup=_build_category_keyboard(categories)
        )
        await state.set_state(CorrectStates.selecting_category)
        await callback.answer()
        return

    if field == 'source':
        # Show source keyboard for incomes
        await callback.message.edit_text(
            "🏷️ Выберите новый источник:",
            reply_markup=_build_source_keyboard()
        )
        await state.set_state(CorrectStates.selecting_category)
        await callback.answer()
        return

    # Text input for amount, description, date
    prompts = {
        'amount': "💰 Введите новую сумму:",
        'description': "📝 Введите новое описание:",
        'date': "📅 Введите новую дату в формате ДД.ММ.ГГГГ:",
    }
    await callback.message.edit_text(prompts.get(field, "Введите новое значение:"))
    await state.set_state(CorrectStates.entering_value)
    await callback.answer()


# --- Step 6a: Text input ---

@router.message(CorrectStates.entering_value)
async def correct_enter_value(message: types.Message, state: FSMContext) -> None:
    """Handle text input for new value."""
    data = await state.get_data()
    field = data.get('correction_field')
    old_values = data.get('correction_old_values', {})

    # Validate based on field type
    if field == 'amount':
        try:
            new_value = float(message.text.strip().replace(',', '.').replace(' ', ''))
            if new_value <= 0:
                raise ValueError
        except (ValueError, TypeError):
            await message.answer("❌ Введите корректную сумму. Например: 1500")
            return
        old_display = f"{old_values.get('amount', 0):.0f}"
        new_display = f"{new_value:.0f}"

    elif field == 'date':
        try:
            parsed = datetime.strptime(message.text.strip(), '%d.%m.%Y')
            new_value = parsed
        except ValueError:
            await message.answer("❌ Неверный формат даты. Используйте ДД.ММ.ГГГГ")
            return
        old_display = old_values.get('created_at', '')[:10]
        new_display = new_value.strftime('%Y-%m-%d')

    elif field == 'description':
        new_value = message.text.strip()
        if len(new_value) < 2:
            await message.answer("❌ Описание должно быть не менее 2 символов.")
            return
        old_display = old_values.get('description', '')
        new_display = new_value

    else:
        new_value = message.text.strip()
        old_display = str(old_values.get(field, ''))
        new_display = new_value

    await state.update_data(correction_new_value=new_value)

    field_labels = {
        'amount': 'Сумма',
        'description': 'Описание',
        'date': 'Дата',
    }
    field_label = field_labels.get(field, field)

    text = (
        f"📋 <b>Подтвердите изменения:</b>\n\n"
        f"🏷️ Поле: {field_label}\n"
        f"❌ Было: {html_escape(str(old_display))}\n"
        f"✅ Станет: {html_escape(str(new_display))}\n"
    )

    await message.answer(text, parse_mode="HTML",
                         reply_markup=get_correction_confirmation_keyboard())
    await state.set_state(CorrectStates.confirming)


# --- Step 6b: Category selection (expense) ---

@router.callback_query(F.data.startswith("corr_cat_"), CorrectStates.selecting_category)
async def correct_select_category(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle category selection during correction."""
    new_category = callback.data.replace("corr_cat_", "")
    data = await state.get_data()
    old_values = data.get('correction_old_values', {})

    await state.update_data(correction_new_value=new_category)

    text = (
        f"📋 <b>Подтвердите изменения:</b>\n\n"
        f"🏷️ Поле: Категория\n"
        f"❌ Было: {html_escape(str(old_values.get('category', '')))}\n"
        f"✅ Станет: {html_escape(new_category)}\n"
    )

    await callback.message.edit_text(text, parse_mode="HTML",
                                     reply_markup=get_correction_confirmation_keyboard())
    await state.set_state(CorrectStates.confirming)
    await callback.answer()


# --- Step 6c: Source selection (income) ---

@router.callback_query(F.data.startswith("corr_src_"), CorrectStates.selecting_category)
async def correct_select_source(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle source selection during correction."""
    new_source = callback.data.replace("corr_src_", "")
    data = await state.get_data()
    old_values = data.get('correction_old_values', {})

    await state.update_data(correction_new_value=new_source)

    text = (
        f"📋 <b>Подтвердите изменения:</b>\n\n"
        f"🏷️ Поле: Источник\n"
        f"❌ Было: {html_escape(str(old_values.get('source', '')))}\n"
        f"✅ Станет: {html_escape(new_source)}\n"
    )

    await callback.message.edit_text(text, parse_mode="HTML",
                                     reply_markup=get_correction_confirmation_keyboard())
    await state.set_state(CorrectStates.confirming)
    await callback.answer()


# --- Step 7: Confirmation ---

@router.callback_query(F.data == "corr_save", CorrectStates.confirming)
async def correct_save(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Save the correction."""
    data = await state.get_data()
    correction_type = data.get('correction_type')
    item_id = data.get('correction_item_id')
    field = data.get('correction_field')
    new_value = data.get('correction_new_value')

    # Map field name to DB column name
    field_map = {
        'amount': 'amount',
        'description': 'description',
        'date': 'created_at',
        'category': 'category',
        'source': 'source',
    }
    db_field = field_map.get(field, field)

    async with async_session_maker() as session:
        user = await get_or_create_user(session, callback.from_user.id)
        c = await currency_manager.get_currency_symbol_for_user(session, callback.from_user.id)

        if correction_type == 'expense':
            updated = await expense_manager.update_expense(
                session, item_id, user.id, **{db_field: new_value}
            )
        else:
            updated = await income_manager.update_income(
                session, item_id, user.id, **{db_field: new_value}
            )

    if updated:
        await callback.message.edit_text(
            "✅ <b>Запись успешно обновлена!</b>",
            parse_mode="HTML"
        )
    else:
        await callback.message.edit_text(
            "❌ Не удалось обновить запись.",
            parse_mode="HTML"
        )

    await state.clear()
    await callback.answer()


@router.callback_query(F.data == "corr_cancel")
async def correct_cancel(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Cancel the correction flow."""
    await callback.message.edit_text("❌ Корректировка отменена.", reply_markup=InlineKeyboardMarkup(inline_keyboard=[]))
    await state.clear()
    await callback.answer()


# --- Navigation back buttons ---

@router.callback_query(F.data == "corr_back_months")
async def correct_back_to_months(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Go back to month selection."""
    data = await state.get_data()
    correction_type = data.get('correction_type')

    async with async_session_maker() as session:
        user = await get_or_create_user(session, callback.from_user.id)
        if correction_type == 'expense':
            months = await expense_manager.get_months_with_expenses(session, user.id)
        else:
            months = await income_manager.get_months_with_incomes(session, user.id)

    label = "расходов" if correction_type == 'expense' else "доходов"
    await callback.message.edit_text(
        f"📅 <b>Корректировка {label}</b>\n\nВыберите месяц:",
        parse_mode="HTML",
        reply_markup=get_month_keyboard(months)
    )
    await state.set_state(CorrectStates.selecting_month)
    await callback.answer()


@router.callback_query(F.data == "corr_back_dates")
async def correct_back_to_dates(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Go back to date selection for current month."""
    data = await state.get_data()
    month_str = data.get('correction_month')
    correction_type = data.get('correction_type')
    year, month = month_str.split('-')

    async with async_session_maker() as session:
        user = await get_or_create_user(session, callback.from_user.id)
        if correction_type == 'expense':
            dates = await expense_manager.get_dates_with_expenses(session, user.id, int(year), int(month))
        else:
            dates = await income_manager.get_dates_with_incomes(session, user.id, int(year), int(month))

    await callback.message.edit_text(
        "📅 <b>Выберите дату:</b>",
        parse_mode="HTML",
        reply_markup=get_date_keyboard(dates)
    )
    await state.set_state(CorrectStates.selecting_date)
    await callback.answer()


@router.callback_query(F.data == "corr_back_items")
async def correct_back_to_items(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Go back to item list for current date."""
    data = await state.get_data()
    date_str = data.get('correction_date')
    correction_type = data.get('correction_type')
    date_obj = datetime.strptime(date_str, '%Y-%m-%d')

    async with async_session_maker() as session:
        user = await get_or_create_user(session, callback.from_user.id)
        c = await currency_manager.get_currency_symbol_for_user(session, callback.from_user.id)

        if correction_type == 'expense':
            items_raw = await expense_manager.get_expenses_by_date(session, user.id, date_obj)
            item_type = 'exp'
            items = [
                {'id': e.id, 'amount': e.amount, 'description': e.description, 'extra': e.category}
                for e in items_raw
            ]
        else:
            items_raw = await income_manager.get_incomes_by_date(session, user.id, date_obj)
            item_type = 'inc'
            items = [
                {'id': inc.id, 'amount': inc.amount, 'description': inc.description or '', 'extra': inc.source}
                for inc in items_raw
            ]

    label = "расходов" if correction_type == 'expense' else "доходов"
    await callback.message.edit_text(
        f"📋 <b>Список {label} за {date_obj.strftime('%d.%m.%Y')}:</b>\n\nВыберите запись:",
        parse_mode="HTML",
        reply_markup=get_item_list_keyboard(items, item_type, c)
    )
    await state.update_data(correction_item_type=item_type)
    await state.set_state(CorrectStates.selecting_item)
    await callback.answer()

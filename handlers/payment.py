"""Scheduled payment handlers: /payments command and callbacks."""

import logging
from datetime import datetime, timedelta
from html import escape as html_escape

from aiogram import Router, F, types
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import InlineKeyboardMarkup

from db.engine import async_session_maker
from managers.user import get_or_create_user
from managers.scheduled_payment import scheduled_payment_manager
from managers.expense import expense_manager
from managers.category import category_manager
from services.currency import currency_manager
from keyboards.payment import (
    get_payment_period_keyboard, get_payment_confirmation_keyboard,
    get_payment_list_keyboard, get_payment_manage_keyboard,
    get_payment_type_keyboard, get_payment_edit_field_keyboard,
    get_payment_edit_confirmation_keyboard,
)
from keyboards.income import get_income_source_keyboard
from keyboards.category import get_category_keyboard
from managers.income import DEFAULT_INCOME_SOURCES
from states import PaymentStates, PaymentEditStates

logger = logging.getLogger(__name__)

router = Router()


@router.message(Command("payments"))
async def cmd_payments(message: types.Message) -> None:
    """Handle /payments command - show list of scheduled payments."""
    async with async_session_maker() as session:
        user = await get_or_create_user(session, message.from_user.id)
        c = await currency_manager.get_currency_symbol_for_user(session, message.from_user.id)
        payments = await scheduled_payment_manager.get_user_payments(session, user.id, active_only=False)

    if not payments:
        await message.answer(
            "📋 <b>Плановые операции</b>\n\n"
            "У вас пока нет плановых операций.\n"
            "Используйте кнопки ниже, чтобы добавить:",
            parse_mode="HTML",
            reply_markup=get_payment_list_keyboard([])
        )
        return

    response = "📋 <b>Плановые операции</b>\n\n"
    for p in payments:
        status = "✅" if p.is_active else "❌"
        period_map = {
            'daily': 'ежедневный', 'weekly': 'еженедельный',
            'monthly': 'ежемесячный', 'yearly': 'ежегодный',
            None: 'разовый'
        }
        period_text = period_map.get(p.period, p.period or 'разовый')
        next_date = p.next_payment_date.strftime('%d.%m.%Y')
        is_income = getattr(p, 'payment_type', 'expense') == 'income'
        if is_income:
            response += f"{status} 🟢 <b>+{p.amount:.0f} {c}</b> — {html_escape(p.description)} ({period_text}, след. {next_date})\n"
        else:
            response += f"{status} 🔴 -{p.amount:.0f} {c} — {html_escape(p.description)} ({period_text}, след. {next_date})\n"

    await message.answer(
        response.strip(),
        parse_mode="HTML",
        reply_markup=get_payment_list_keyboard(payments, c)
    )


@router.callback_query(F.data == "payment_add")
async def payment_add(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Start adding a new scheduled payment."""
    async with async_session_maker() as session:
        await get_or_create_user(session, callback.from_user.id)
        c = await currency_manager.get_currency_symbol_for_user(session, callback.from_user.id)
    await state.update_data(currency_symbol=c)

    await callback.message.edit_text(
        "➕ <b>Новая плановая операция</b>\n\n"
        "Выберите тип:",
        parse_mode="HTML",
        reply_markup=get_payment_type_keyboard(),
    )
    await state.set_state(PaymentStates.selecting_type)
    await callback.answer()


@router.callback_query(F.data.startswith("payment_type_"), PaymentStates.selecting_type)
async def payment_select_type(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle payment type selection (expense/income)."""
    payment_type = callback.data.replace("payment_type_", "")  # 'expense' or 'income'
    await state.update_data(payment_type=payment_type)

    label = "расход" if payment_type == "expense" else "доход"
    await callback.message.edit_text(
        f"➕ <b>Новая плановая операция ({label})</b>\n\n"
        f"Введите сумму:",
        parse_mode="HTML",
    )
    await state.set_state(PaymentStates.entering_amount)
    await callback.answer()


@router.message(PaymentStates.entering_amount)
async def payment_enter_amount(message: types.Message, state: FSMContext) -> None:
    """Handle payment amount input."""
    try:
        amount = float(message.text.strip().replace(',', '.').replace(' ', ''))
        if amount <= 0:
            raise ValueError
    except (ValueError, TypeError):
        await message.answer("❌ Введите корректную сумму. Например: 15000")
        return

    await state.update_data(amount=amount)
    await message.answer("📝 Введите описание платежа:")
    await state.set_state(PaymentStates.entering_description)


@router.message(PaymentStates.entering_description)
async def payment_enter_description(message: types.Message, state: FSMContext) -> None:
    """Handle payment description input."""
    description = message.text.strip()
    if len(description) < 2:
        await message.answer("❌ Описание должно быть не менее 2 символов.")
        return

    await state.update_data(description=description)

    # Show date prompt
    await message.answer(
        "📅 Введите дату следующего платежа в формате ДД.ММ.ГГГГ\n"
        "(или отправьте 'сегодня' / 'завтра'):"
    )
    await state.set_state(PaymentStates.entering_date)


@router.message(PaymentStates.entering_date)
async def payment_enter_date(message: types.Message, state: FSMContext) -> None:
    """Handle payment date input."""
    text = message.text.strip().lower()

    if text == 'сегодня' or text == 'today':
        next_date = datetime.utcnow().replace(hour=9, minute=0, second=0, microsecond=0)
    elif text == 'завтра' or text == 'tomorrow':
        next_date = (datetime.utcnow() + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)
    else:
        try:
            parsed = datetime.strptime(text, '%d.%m.%Y')
            next_date = parsed.replace(hour=9, minute=0, second=0, microsecond=0)
        except ValueError:
            await message.answer("❌ Неверный формат даты. Используйте ДД.ММ.ГГГГ или 'сегодня'/'завтра'.")
            return

    await state.update_data(next_date=next_date)

    # Show category/source selection depending on payment type
    data = await state.get_data()
    is_income = data.get('payment_type', 'expense') == 'income'

    if is_income:
        await message.answer(
            "🏷️ Выберите источник дохода:",
            reply_markup=get_income_source_keyboard(),
        )
        await state.set_state(PaymentStates.selecting_category)
    else:
        async with async_session_maker() as session:
            user = await get_or_create_user(session, message.from_user.id)
            categories = await category_manager.get_user_categories(session, user.id)

        if categories:
            await message.answer(
                "🏷️ Выберите категорию для платежа:",
                reply_markup=get_category_keyboard(categories)
            )
            await state.set_state(PaymentStates.selecting_category)
        else:
            await state.update_data(category=None)
            await message.answer(
                "🔄 Выберите периодичность платежа:",
                reply_markup=get_payment_period_keyboard()
            )
            await state.set_state(PaymentStates.selecting_period)


@router.callback_query(F.data.startswith("income_source_"), PaymentStates.selecting_category)
async def payment_select_income_source(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle income source selection for scheduled income payment."""
    source = callback.data.replace("income_source_", "")
    await state.update_data(category=source)

    await callback.message.edit_text(
        "🔄 Выберите периодичность:",
        reply_markup=get_payment_period_keyboard()
    )
    await state.set_state(PaymentStates.selecting_period)
    await callback.answer()


@router.callback_query(F.data.startswith("category_"), PaymentStates.selecting_category)
async def payment_select_category(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle category selection for payment."""
    # Only handle if we're in payment flow (not expense flow)
    category = callback.data.replace("category_", "")
    await state.update_data(category=category)

    await callback.message.edit_text(
        "🔄 Выберите периодичность платежа:",
        reply_markup=get_payment_period_keyboard()
    )
    await state.set_state(PaymentStates.selecting_period)
    await callback.answer()


@router.callback_query(F.data.startswith("payment_period_"), PaymentStates.selecting_period)
async def payment_select_period(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle payment period selection and show confirmation."""
    period_raw = callback.data.replace("payment_period_", "")
    period = None if period_raw == 'once' else period_raw

    data = await state.get_data()
    data['period'] = period
    await state.update_data(period=period)

    period_map = {
        None: 'разовый', 'daily': 'ежедневный', 'weekly': 'еженедельный',
        'monthly': 'ежемесячный', 'yearly': 'ежегодный'
    }

    payment_type = data.get('payment_type', 'expense')
    type_label = "Расход" if payment_type == "expense" else "Доход"

    text = (
        f"📋 <b>Подтвердите плановую операцию ({type_label}):</b>\n\n"
        f"💰 Сумма: {data['amount']:.0f} {data.get('currency_symbol', '₽')}\n"
        f"📝 Описание: {html_escape(data['description'])}\n"
    )
    if data.get('category'):
        text += f"🏷️ Категория: {html_escape(data['category'])}\n"
    text += f"📅 Дата: {data['next_date'].strftime('%d.%m.%Y')}\n"
    text += f"🔄 Период: {period_map.get(period, period or 'разовый')}\n"

    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=get_payment_confirmation_keyboard())
    await state.set_state(PaymentStates.confirming)
    await callback.answer()


@router.callback_query(F.data == "payment_save", PaymentStates.confirming)
async def payment_save(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Save the scheduled payment."""
    data = await state.get_data()

    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, callback.from_user.id,
            callback.from_user.username, callback.from_user.first_name
        )
        payment = await scheduled_payment_manager.add_payment(
            session, user.id,
            data['amount'], data['description'],
            data.get('category'), data['next_date'],
            data.get('period'),
            payment_type=data.get('payment_type', 'expense'),
        )

    period_map = {
        None: 'разовый', 'daily': 'ежедневный', 'weekly': 'еженедельный',
        'monthly': 'ежемесячный', 'yearly': 'ежегодный'
    }

    payment_type = data.get('payment_type', 'expense')
    type_label = "расход" if payment_type == "expense" else "доход"

    text = (
        f"✅ <b>Плановая операция ({type_label}) сохранена!</b>\n\n"
        f"💰 Сумма: {payment.amount:.0f} {data.get('currency_symbol', '₽')}\n"
        f"📝 Описание: {html_escape(payment.description)}\n"
        f"📅 Дата: {payment.next_payment_date.strftime('%d.%m.%Y')}\n"
        f"🔄 Период: {period_map.get(payment.period, payment.period or 'разовый')}\n"
    )

    await callback.message.edit_text(text, parse_mode="HTML")
    await state.clear()
    await callback.answer()


@router.callback_query(F.data == "payment_close")
async def payment_close(callback: types.CallbackQuery) -> None:
    """Close payment list without any FSM state requirement."""
    await callback.message.edit_text("📋 Панель плановых операций закрыта.", reply_markup=InlineKeyboardMarkup(inline_keyboard=[]))
    await callback.answer()


@router.callback_query(F.data == "payment_cancel", PaymentStates.confirming, PaymentStates.selecting_period, PaymentStates.selecting_category)
async def payment_cancel(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Cancel payment creation."""
    await callback.message.edit_text("❌ Добавление платежа отменено.", reply_markup=InlineKeyboardMarkup(inline_keyboard=[]))
    await state.clear()
    await callback.answer()


@router.callback_query(F.data.startswith("manage_payment_"))
async def payment_manage(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle payment selection for management."""
    payment_id = int(callback.data.replace("manage_payment_", ""))

    async with async_session_maker() as session:
        from db.models import ScheduledPayment
        payment = await session.get(ScheduledPayment, payment_id)
        c = await currency_manager.get_currency_symbol_for_user(session, callback.from_user.id)

    if not payment:
        await callback.message.edit_text("❌ Платеж не найден.")
        await callback.answer()
        return

    period_map = {
        None: 'разовый', 'daily': 'ежедневный', 'weekly': 'еженедельный',
        'monthly': 'ежемесячный', 'yearly': 'ежегодный'
    }
    status = "✅ Активен" if payment.is_active else "❌ Неактивен"

    text = (
        f"📋 <b>Плановая операция</b>\n\n"
    )
    is_income = getattr(payment, 'payment_type', 'expense') == 'income'
    type_label = "🟢 Доход" if is_income else "🔴 Расход"
    amount_str = f"<b>+{payment.amount:.0f} {c}</b>" if is_income else f"-{payment.amount:.0f} {c}"
    text += (
        f"📌 Тип: {type_label}\n"
        f"💰 Сумма: {amount_str}\n"
        f"📝 Описание: {html_escape(payment.description)}\n"
        f"📅 Следующая дата: {payment.next_payment_date.strftime('%d.%m.%Y')}\n"
        f"🔄 Период: {period_map.get(payment.period, payment.period or 'разовый')}\n"
        f"📌 Статус: {status}\n"
    )

    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=get_payment_manage_keyboard(payment_id))
    await callback.answer()


@router.callback_query(F.data.startswith("payment_deactivate_"))
async def payment_deactivate(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Deactivate a scheduled payment."""
    payment_id = int(callback.data.replace("payment_deactivate_", ""))

    async with async_session_maker() as session:
        deactivated = await scheduled_payment_manager.deactivate_payment(session, payment_id)

    if deactivated:
        await callback.message.edit_text("✅ Платеж деактивирован. Напоминания больше не будут приходить.")
    else:
        await callback.message.edit_text("❌ Не удалось деактивировать платеж.")
    await callback.answer()


@router.callback_query(F.data.startswith("payment_delete_"))
async def payment_delete(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Delete a scheduled payment."""
    payment_id = int(callback.data.replace("payment_delete_", ""))

    async with async_session_maker() as session:
        deleted = await scheduled_payment_manager.delete_payment(session, payment_id)

    if deleted:
        await callback.message.edit_text("✅ Платеж удален.")
    else:
        await callback.message.edit_text("❌ Не удалось удалить платеж.")
    await callback.answer()


@router.callback_query(F.data == "payment_back_list")
async def payment_back_list(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Return to payment list."""
    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, callback.from_user.id,
            callback.from_user.username, callback.from_user.first_name
        )
        c = await currency_manager.get_currency_symbol_for_user(session, callback.from_user.id)
        payments = await scheduled_payment_manager.get_user_payments(session, user.id, active_only=False)

    if not payments:
        await callback.message.edit_text(
            "📋 <b>Плановые операции</b>\n\nУ вас нет плановых операций.",
            parse_mode="HTML",
            reply_markup=get_payment_list_keyboard([])
        )
    else:
        response = "📋 <b>Плановые операции</b>\n\n"
        for p in payments:
            status = "✅" if p.is_active else "❌"
            period_map = {None: 'разовый', 'daily': 'ежедн.', 'weekly': 'еженед.',
                          'monthly': 'ежемес.', 'yearly': 'ежегод.'}
            period_text = period_map.get(p.period, p.period or 'разовый')
            is_income = getattr(p, 'payment_type', 'expense') == 'income'
            if is_income:
                response += f"{status} 🟢 <b>+{p.amount:.0f} {c}</b> — {html_escape(p.description)} ({period_text})\n"
            else:
                response += f"{status} 🔴 -{p.amount:.0f} {c} — {html_escape(p.description)} ({period_text})\n"
        await callback.message.edit_text(response.strip(), parse_mode="HTML",
                                         reply_markup=get_payment_list_keyboard(payments, c))
    await callback.answer()


# --- Callback for recording payment as expense (from reminder) ---

@router.callback_query(F.data.startswith("record_payment_"))
async def record_payment_as_expense(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle 'Record' button from payment reminder."""
    payment_id = int(callback.data.replace("record_payment_", ""))

    async with async_session_maker() as session:
        from db.models import ScheduledPayment
        payment = await session.get(ScheduledPayment, payment_id)
        if not payment:
            await callback.message.edit_text("❌ Платеж не найден.")
            await callback.answer()
            return

        user = await get_or_create_user(
            session, callback.from_user.id,
            callback.from_user.username, callback.from_user.first_name
        )
        c = await currency_manager.get_currency_symbol_for_user(session, callback.from_user.id)

        is_income = getattr(payment, 'payment_type', 'expense') == 'income'

        if is_income:
            from managers.income import income_manager
            record = await income_manager.add_income(
                session, user.id,
                payment.amount,
                payment.category or "Другое",
                payment.description,
            )
            label = "Доход записан"
            cat_label = html_escape(record.source)
        else:
            record = await expense_manager.add_expense(
                session, user.id,
                payment.amount,
                payment.category or "Другие",
                payment.description,
                f"[Плановая операция] {payment.description}"
            )
            label = "Расход записан"
            cat_label = html_escape(record.category)

    await callback.message.edit_text(
        f"✅ <b>{label} из плановой операции!</b>\n\n"
        f"💰 Сумма: {record.amount:.0f} {c}\n"
        f"🏷️ Категория: {cat_label}\n"
        f"📝 Описание: {html_escape(record.description)}",
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data.startswith("skip_payment_"))
async def skip_payment(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle 'Skip' button from payment reminder."""
    payment_id = int(callback.data.replace("skip_payment_", ""))

    async with async_session_maker() as session:
        # Advance the next date for recurring payments
        if True:
            from db.models import ScheduledPayment
            payment = await session.get(ScheduledPayment, payment_id)
            if payment:
                if payment.period:
                    await scheduled_payment_manager.advance_next_date(session, payment_id)
                else:
                    await scheduled_payment_manager.mark_reminded(session, payment_id)

    await callback.message.edit_text("⏭️ Операция пропущена.")
    await callback.answer()


# --- Payment editing handlers ---

def _build_pedit_category_keyboard(categories: list) -> types.InlineKeyboardMarkup:
    """Build category keyboard with pedit_cat_ prefix."""
    buttons = []
    row = []
    for i, cat in enumerate(categories):
        row.append(types.InlineKeyboardButton(text=cat, callback_data=f"pedit_cat_{cat}"))
        if len(row) == 2 or i == len(categories) - 1:
            buttons.append(row)
            row = []
    buttons.append([types.InlineKeyboardButton(text="❌ Отмена", callback_data="pedit_cancel")])
    return types.InlineKeyboardMarkup(inline_keyboard=buttons)


def _build_pedit_source_keyboard() -> types.InlineKeyboardMarkup:
    """Build source keyboard with pedit_src_ prefix."""
    buttons = []
    row = []
    for i, source in enumerate(DEFAULT_INCOME_SOURCES):
        row.append(types.InlineKeyboardButton(text=source, callback_data=f"pedit_src_{source}"))
        if len(row) == 2 or i == len(DEFAULT_INCOME_SOURCES) - 1:
            buttons.append(row)
            row = []
    buttons.append([types.InlineKeyboardButton(text="❌ Отмена", callback_data="pedit_cancel")])
    return types.InlineKeyboardMarkup(inline_keyboard=buttons)


def _build_pedit_period_keyboard() -> types.InlineKeyboardMarkup:
    """Build period keyboard with pedit_period_ prefix."""
    buttons = [
        [
            types.InlineKeyboardButton(text="📅 Разовый", callback_data="pedit_period_once"),
            types.InlineKeyboardButton(text="📆 Ежедневно", callback_data="pedit_period_daily")
        ],
        [
            types.InlineKeyboardButton(text="📊 Еженедельно", callback_data="pedit_period_weekly"),
            types.InlineKeyboardButton(text="🗓️ Ежемесячно", callback_data="pedit_period_monthly")
        ],
        [
            types.InlineKeyboardButton(text="🔄 Ежегодно", callback_data="pedit_period_yearly"),
        ],
        [
            types.InlineKeyboardButton(text="❌ Отмена", callback_data="pedit_cancel")
        ]
    ]
    return types.InlineKeyboardMarkup(inline_keyboard=buttons)


def _build_pedit_type_keyboard() -> types.InlineKeyboardMarkup:
    """Build payment type keyboard with pedit_type_ prefix."""
    buttons = [
        [
            types.InlineKeyboardButton(text="🔴 Расход", callback_data="pedit_type_expense"),
            types.InlineKeyboardButton(text="🟢 Доход", callback_data="pedit_type_income"),
        ],
        [
            types.InlineKeyboardButton(text="❌ Отмена", callback_data="pedit_cancel")
        ]
    ]
    return types.InlineKeyboardMarkup(inline_keyboard=buttons)


async def _show_payment_card(callback: types.CallbackQuery, payment_id: int) -> None:
    """Show payment detail card (used after edit save/cancel)."""
    async with async_session_maker() as session:
        from db.models import ScheduledPayment
        payment = await session.get(ScheduledPayment, payment_id)
        c = await currency_manager.get_currency_symbol_for_user(session, callback.from_user.id)

    if not payment:
        await callback.message.edit_text("❌ Платеж не найден.")
        return

    period_map = {
        None: 'разовый', 'daily': 'ежедневный', 'weekly': 'еженедельный',
        'monthly': 'ежемесячный', 'yearly': 'ежегодный'
    }
    status = "✅ Активен" if payment.is_active else "❌ Неактивен"
    is_income = getattr(payment, 'payment_type', 'expense') == 'income'
    type_label = "🟢 Доход" if is_income else "🔴 Расход"
    amount_str = f"<b>+{payment.amount:.0f} {c}</b>" if is_income else f"-{payment.amount:.0f} {c}"

    text = (
        f"📋 <b>Плановая операция</b>\n\n"
        f"📌 Тип: {type_label}\n"
        f"💰 Сумма: {amount_str}\n"
        f"📝 Описание: {html_escape(payment.description)}\n"
        f"📅 Следующая дата: {payment.next_payment_date.strftime('%d.%m.%Y')}\n"
        f"🔄 Период: {period_map.get(payment.period, payment.period or 'разовый')}\n"
        f"📌 Статус: {status}\n"
    )

    await callback.message.edit_text(text, parse_mode="HTML",
                                     reply_markup=get_payment_manage_keyboard(payment_id))


@router.callback_query(F.data.startswith("payment_edit_"))
async def payment_edit(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Open field selection for editing a scheduled payment."""
    payment_id = int(callback.data.replace("payment_edit_", ""))

    async with async_session_maker() as session:
        from db.models import ScheduledPayment
        payment = await session.get(ScheduledPayment, payment_id)

    if not payment:
        await callback.message.edit_text("❌ Платеж не найден.")
        await callback.answer()
        return

    payment_type = getattr(payment, 'payment_type', 'expense')
    old_values = {
        'amount': payment.amount,
        'description': payment.description,
        'category': payment.category,
        'next_payment_date': payment.next_payment_date.isoformat(),
        'period': payment.period,
        'payment_type': payment_type,
    }

    await state.update_data(
        edit_payment_id=payment_id,
        edit_payment_type=payment_type,
        edit_old_values=old_values
    )

    await callback.message.edit_text(
        "✏️ <b>Редактирование плановой операции</b>\n\n"
        "Выберите поле для изменения:",
        parse_mode="HTML",
        reply_markup=get_payment_edit_field_keyboard(payment_type)
    )
    await state.set_state(PaymentEditStates.selecting_field)
    await callback.answer()


@router.callback_query(F.data.startswith("pedit_field_"), PaymentEditStates.selecting_field)
async def payment_edit_select_field(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Route to appropriate input based on selected field."""
    field = callback.data.replace("pedit_field_", "")
    await state.update_data(edit_field=field)

    data = await state.get_data()
    payment_type = data.get('edit_payment_type', 'expense')

    if field == 'category':
        if payment_type == 'income':
            await callback.message.edit_text(
                "🏷️ Выберите новый источник:",
                reply_markup=_build_pedit_source_keyboard()
            )
        else:
            async with async_session_maker() as session:
                user = await get_or_create_user(session, callback.from_user.id)
                categories = await category_manager.get_user_categories(session, user.id)
            await callback.message.edit_text(
                "🏷️ Выберите новую категорию:",
                reply_markup=_build_pedit_category_keyboard(categories)
            )
        await state.set_state(PaymentEditStates.selecting_category)
        await callback.answer()
        return

    if field == 'period':
        await callback.message.edit_text(
            "🔄 Выберите новую периодичность:",
            reply_markup=_build_pedit_period_keyboard()
        )
        await state.set_state(PaymentEditStates.selecting_period)
        await callback.answer()
        return

    if field == 'type':
        await callback.message.edit_text(
            "📌 Выберите новый тип:",
            reply_markup=_build_pedit_type_keyboard()
        )
        await state.set_state(PaymentEditStates.selecting_field)
        await callback.answer()
        return

    # Text input for amount, description, date
    prompts = {
        'amount': "💰 Введите новую сумму:",
        'description': "📝 Введите новое описание:",
        'date': "📅 Введите новую дату в формате ДД.ММ.ГГГГ:",
    }
    await callback.message.edit_text(prompts.get(field, "Введите новое значение:"))
    await state.set_state(PaymentEditStates.entering_value)
    await callback.answer()


@router.message(PaymentEditStates.entering_value)
async def payment_edit_enter_value(message: types.Message, state: FSMContext) -> None:
    """Handle text input for payment field editing."""
    data = await state.get_data()
    field = data.get('edit_field')
    old_values = data.get('edit_old_values', {})

    if field == 'amount':
        try:
            new_value = float(message.text.strip().replace(',', '.').replace(' ', ''))
            if new_value <= 0:
                raise ValueError
        except (ValueError, TypeError):
            await message.answer("❌ Введите корректную сумму. Например: 15000")
            return
        old_display = f"{old_values.get('amount', 0):.0f}"
        new_display = f"{new_value:.0f}"

    elif field == 'date':
        try:
            parsed = datetime.strptime(message.text.strip(), '%d.%m.%Y')
            new_value = parsed.replace(hour=9, minute=0, second=0, microsecond=0)
        except ValueError:
            await message.answer("❌ Неверный формат даты. Используйте ДД.ММ.ГГГГ")
            return
        old_display = old_values.get('next_payment_date', '')[:10]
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

    await state.update_data(edit_new_value=new_value)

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
                         reply_markup=get_payment_edit_confirmation_keyboard())
    await state.set_state(PaymentEditStates.confirming)


@router.callback_query(F.data.startswith("pedit_period_"), PaymentEditStates.selecting_period)
async def payment_edit_select_period(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle period selection during payment edit."""
    period_raw = callback.data.replace("pedit_period_", "")
    new_period = None if period_raw == 'once' else period_raw
    data = await state.get_data()
    old_values = data.get('edit_old_values', {})

    await state.update_data(edit_new_value=new_period)

    period_map = {
        None: 'разовый', 'daily': 'ежедневный', 'weekly': 'еженедельный',
        'monthly': 'ежемесячный', 'yearly': 'ежегодный'
    }

    text = (
        f"📋 <b>Подтвердите изменения:</b>\n\n"
        f"🏷️ Поле: Периодичность\n"
        f"❌ Было: {period_map.get(old_values.get('period'), old_values.get('period') or 'разовый')}\n"
        f"✅ Станет: {period_map.get(new_period, new_period or 'разовый')}\n"
    )

    await callback.message.edit_text(text, parse_mode="HTML",
                                     reply_markup=get_payment_edit_confirmation_keyboard())
    await state.set_state(PaymentEditStates.confirming)
    await callback.answer()


@router.callback_query(F.data.startswith("pedit_cat_"), PaymentEditStates.selecting_category)
async def payment_edit_select_category(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle category selection during payment edit."""
    new_category = callback.data.replace("pedit_cat_", "")
    data = await state.get_data()
    old_values = data.get('edit_old_values', {})

    await state.update_data(edit_new_value=new_category)

    text = (
        f"📋 <b>Подтвердите изменения:</b>\n\n"
        f"🏷️ Поле: Категория\n"
        f"❌ Было: {html_escape(str(old_values.get('category') or '—'))}\n"
        f"✅ Станет: {html_escape(new_category)}\n"
    )

    await callback.message.edit_text(text, parse_mode="HTML",
                                     reply_markup=get_payment_edit_confirmation_keyboard())
    await state.set_state(PaymentEditStates.confirming)
    await callback.answer()


@router.callback_query(F.data.startswith("pedit_src_"), PaymentEditStates.selecting_category)
async def payment_edit_select_source(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle source selection during payment edit."""
    new_source = callback.data.replace("pedit_src_", "")
    data = await state.get_data()
    old_values = data.get('edit_old_values', {})

    await state.update_data(edit_new_value=new_source)

    text = (
        f"📋 <b>Подтвердите изменения:</b>\n\n"
        f"🏷️ Поле: Источник\n"
        f"❌ Было: {html_escape(str(old_values.get('category') or '—'))}\n"
        f"✅ Станет: {html_escape(new_source)}\n"
    )

    await callback.message.edit_text(text, parse_mode="HTML",
                                     reply_markup=get_payment_edit_confirmation_keyboard())
    await state.set_state(PaymentEditStates.confirming)
    await callback.answer()


@router.callback_query(F.data.startswith("pedit_type_"), PaymentEditStates.selecting_field)
async def payment_edit_select_type(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle type selection during payment edit."""
    new_type = callback.data.replace("pedit_type_", "")
    data = await state.get_data()
    old_values = data.get('edit_old_values', {})

    await state.update_data(edit_field='type', edit_new_value=new_type)

    old_label = "Расход" if old_values.get('payment_type') == 'expense' else "Доход"
    new_label = "Расход" if new_type == 'expense' else "Доход"

    text = (
        f"📋 <b>Подтвердите изменения:</b>\n\n"
        f"🏷️ Поле: Тип\n"
        f"❌ Было: {old_label}\n"
        f"✅ Станет: {new_label}\n"
    )

    await callback.message.edit_text(text, parse_mode="HTML",
                                     reply_markup=get_payment_edit_confirmation_keyboard())
    await state.set_state(PaymentEditStates.confirming)
    await callback.answer()


@router.callback_query(F.data == "pedit_save", PaymentEditStates.confirming)
async def payment_edit_save(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Save payment edit."""
    data = await state.get_data()
    payment_id = data.get('edit_payment_id')
    field = data.get('edit_field')
    new_value = data.get('edit_new_value')

    # Map field name to DB column
    field_map = {
        'amount': 'amount',
        'description': 'description',
        'date': 'next_payment_date',
        'period': 'period',
        'type': 'payment_type',
        'category': 'category',
    }
    db_field = field_map.get(field, field)

    async with async_session_maker() as session:
        user = await get_or_create_user(session, callback.from_user.id)
        updated = await scheduled_payment_manager.update_payment(
            session, payment_id, user.id, **{db_field: new_value}
        )

    if updated:
        await callback.message.edit_text("✅ <b>Плановая операция обновлена!</b>", parse_mode="HTML")
    else:
        await callback.message.edit_text("❌ Не удалось обновить операцию.", parse_mode="HTML")

    await state.clear()
    await callback.answer()


@router.callback_query(F.data == "pedit_cancel")
async def payment_edit_cancel(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Cancel payment editing."""
    data = await state.get_data()
    payment_id = data.get('edit_payment_id')

    await state.clear()

    if payment_id:
        await _show_payment_card(callback, payment_id)
    else:
        await callback.message.edit_text("❌ Редактирование отменено.", reply_markup=InlineKeyboardMarkup(inline_keyboard=[]))
    await callback.answer()

"""Expense handlers: /today, /week, /month, /category, /stats, text/voice input, callbacks."""

import logging
import os
from collections import defaultdict
from datetime import datetime, timedelta
from html import escape as html_escape
from typing import Dict, List

from aiogram import Bot, Router, F, types
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import FSInputFile

from db.engine import async_session_maker
from db.models import Category, Expense
from managers.user import get_or_create_user
from managers.expense import expense_manager
from managers.category import category_manager
from services.ai import AIProcessor
from services.transcription import TranscriptionService
from services.currency import currency_manager
from keyboards.common import get_confirmation_keyboard, get_expense_confirmation_keyboard
from keyboards.category import get_category_keyboard, get_category_report_keyboard
from states import ExpenseStates

logger = logging.getLogger(__name__)

router = Router()
fallback_router = Router()

# These will be injected from bot.py via set_services
_ai_processor: AIProcessor = None
_transcription_service: TranscriptionService = None
_bot: Bot = None


def set_services(ai_processor: AIProcessor, transcription_service: TranscriptionService, bot: Bot):
    global _ai_processor, _transcription_service, _bot
    _ai_processor = ai_processor
    _transcription_service = transcription_service
    _bot = bot


@router.message(Command("today"))
async def cmd_today(message: types.Message) -> None:
    """Handle /today command."""
    async with async_session_maker() as session:
        user = await get_or_create_user(session, message.from_user.id)
        c = await currency_manager.get_currency_symbol_for_user(session, message.from_user.id)
        today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        expenses = await expense_manager.get_expenses_by_period(session, user.id, today_start)

    if not expenses:
        await message.answer("📭 За сегодня расходов нет.")
        return

    by_category: Dict[str, List[Expense]] = {}
    for e in expenses:
        if e.category not in by_category:
            by_category[e.category] = []
        by_category[e.category].append(e)

    category_totals = {cat: sum(e.amount for e in exps) for cat, exps in by_category.items()}
    sorted_categories = sorted(category_totals.items(), key=lambda x: x[1], reverse=True)
    total = sum(e.amount for e in expenses)
    today_str = datetime.utcnow().strftime('%d.%m.%Y')

    response = f"📅 <b>Расходы за сегодня</b> ({today_str})\n💰 Всего: {total:.0f} {c}\n\n"
    for category, cat_total in sorted_categories:
        category_expenses = sorted(by_category[category], key=lambda x: x.created_at, reverse=True)
        response += f"🏷️ <b>{html_escape(category)}: {cat_total:.0f} {c}</b>\n"
        for e in category_expenses:
            time_str = e.created_at.strftime('%H:%M')
            desc = f" — {html_escape(e.description)}" if e.description else ""
            response += f"• {time_str} — {e.amount:.0f} {c}{desc}\n"
        response += "\n"

    await message.answer(response.strip(), parse_mode="HTML")


@router.message(Command("week"))
async def cmd_week(message: types.Message) -> None:
    """Handle /week command."""
    async with async_session_maker() as session:
        user = await get_or_create_user(session, message.from_user.id)
        c = await currency_manager.get_currency_symbol_for_user(session, message.from_user.id)
        week_start = datetime.utcnow() - timedelta(days=datetime.utcnow().weekday())
        week_start = week_start.replace(hour=0, minute=0, second=0, microsecond=0)
        expenses = await expense_manager.get_expenses_by_period(session, user.id, week_start)

    if not expenses:
        await message.answer("📭 За эту неделю расходов нет.")
        return

    by_category: Dict[str, List[Expense]] = {}
    for e in expenses:
        if e.category not in by_category:
            by_category[e.category] = []
        by_category[e.category].append(e)

    category_totals = {cat: sum(e.amount for e in exps) for cat, exps in by_category.items()}
    sorted_categories = sorted(category_totals.items(), key=lambda x: x[1], reverse=True)
    total = sum(e.amount for e in expenses)
    week_end = week_start + timedelta(days=6)

    response = (
        f"📅 <b>Расходы за неделю</b>\n"
        f"📆 {week_start.strftime('%d.%m')} - {week_end.strftime('%d.%m')}\n"
        f"💰 Всего: {total:.0f} {c}\n\n"
    )
    for category, cat_total in sorted_categories:
        category_expenses = sorted(by_category[category], key=lambda x: x.created_at, reverse=True)
        response += f"🏷️ <b>{html_escape(category)}: {cat_total:.0f} {c}</b>\n"
        for e in category_expenses:
            date_str = e.created_at.strftime('%d.%m')
            desc = f" — {html_escape(e.description)}" if e.description else ""
            response += f"• {date_str} — {e.amount:.0f} {c}{desc}\n"
        response += "\n"

    await message.answer(response.strip(), parse_mode="HTML")


@router.message(Command("month"))
async def cmd_month(message: types.Message) -> None:
    """Handle /month command."""
    async with async_session_maker() as session:
        user = await get_or_create_user(session, message.from_user.id)
        c = await currency_manager.get_currency_symbol_for_user(session, message.from_user.id)
        month_start = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        expenses = await expense_manager.get_expenses_by_period(session, user.id, month_start)

    if not expenses:
        await message.answer("📭 За этот месяц расходов нет.")
        return

    weeks: Dict[int, List[Expense]] = defaultdict(list)
    for e in expenses:
        week_num = (e.created_at.day - 1) // 7 + 1
        weeks[week_num].append(e)

    total = sum(e.amount for e in expenses)
    month_name = month_start.strftime('%B %Y')
    response = f"📅 <b>Расходы за месяц ({month_name})</b>\n💰 Всего: {total:.0f} {c}\n\n"

    for week_num in sorted(weeks.keys()):
        week_expenses = weeks[week_num]
        week_total = sum(e.amount for e in week_expenses)
        week_start_day = (week_num - 1) * 7 + 1
        week_end_day = min(week_num * 7, (month_start.replace(month=month_start.month % 12 + 1, day=1) - timedelta(days=1)).day)

        response += f"📊 <b>Неделя {week_num}</b> ({week_start_day:02d}.{month_start.strftime('%m')} - {week_end_day:02d}.{month_start.strftime('%m')})\n💰 Всего: {week_total:.0f} {c}\n\n"

        by_category: Dict[str, List[Expense]] = defaultdict(list)
        for e in week_expenses:
            by_category[e.category].append(e)

        category_totals = {cat: sum(ex.amount for ex in exps) for cat, exps in by_category.items()}
        sorted_categories = sorted(category_totals.items(), key=lambda x: x[1], reverse=True)

        for category, cat_total in sorted_categories:
            category_expenses = sorted(by_category[category], key=lambda x: x.created_at, reverse=True)
            response += f"🏷️ <b>{html_escape(category)}: {cat_total:.0f} {c}</b>\n"
            for e in category_expenses:
                date_str = e.created_at.strftime('%d.%m')
                desc = f" — {html_escape(e.description)}" if e.description else ""
                response += f"• {date_str} — {e.amount:.0f} {c}{desc}\n"
            response += "\n"

    await message.answer(response.strip(), parse_mode="HTML")


@router.message(Command("category"))
async def cmd_category(message: types.Message) -> None:
    """Handle /category command."""
    async with async_session_maker() as session:
        user = await get_or_create_user(session, message.from_user.id)
        categories = await category_manager.get_user_categories(session, user.id)

    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        if not categories:
            await message.answer("❌ Сначала создайте категории через /categories")
            return
        await message.answer(
            "🏷️ <b>Выберите категорию:</b>",
            parse_mode="HTML",
            reply_markup=get_category_report_keyboard(categories)
        )
        return

    category_name = args[1].strip()
    if category_name not in categories:
        await message.answer(
            f"❌ Категория '{html_escape(category_name)}' не найдена.\n\n"
            f"Доступные: {', '.join(categories) if categories else 'Сначала создайте категории через /categories'}"
        )
        return

    async with async_session_maker() as session:
        user = await get_or_create_user(session, message.from_user.id)
        c = await currency_manager.get_currency_symbol_for_user(session, message.from_user.id)
        expenses = await expense_manager.get_expenses_by_category(session, user.id, category_name)

    if not expenses:
        await message.answer(f"📭 Расходов в категории '{html_escape(category_name)}' нет.")
        return

    total = sum(e.amount for e in expenses)
    response = f"📊 <b>Расходы: {html_escape(category_name)}</b>\n💰 Всего: {total:.2f} {c}\n📝 Записей: {len(expenses)}\n\n"

    for expense in expenses[:20]:
        date_str = expense.created_at.strftime("%d.%m")
        response += f"• {date_str} - {expense.amount:.0f} {c}\n"
        if expense.description:
            response += f"  └ {html_escape(expense.description)}\n"

    await message.answer(response, parse_mode="HTML")


@router.message(Command("stats"))
async def cmd_stats(message: types.Message) -> None:
    """Handle /stats command."""
    async with async_session_maker() as session:
        user = await get_or_create_user(session, message.from_user.id)
        c = await currency_manager.get_currency_symbol_for_user(session, message.from_user.id)
        month_start = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        stats = await expense_manager.get_category_stats(session, user.id, month_start)

    if not stats:
        await message.answer("📭 За этот месяц расходов нет.")
        return

    total = sum(s['total'] for s in stats)
    response = f"📊 <b>Статистика за месяц</b>\n💰 Всего: {total:.2f} {c}\n\n"

    for stat in stats:
        percentage = (stat['total'] / total * 100) if total > 0 else 0
        response += f"• {stat['category']}: {stat['total']:.0f} {c} ({percentage:.1f}%)\n"

    await message.answer(response, parse_mode="HTML")


# --- Text message handler (direct expense entry) ---
# Registered in fallback_router so it runs AFTER all other routers,
# preventing it from intercepting FSM inputs in /payments, /income, etc.

@fallback_router.message(F.text & ~F.text.startswith("/"))
async def handle_text_message(message: types.Message) -> None:
    """Handle text messages as expense entries."""
    user_input = message.text.strip()
    if len(user_input) < 3 or not any(c.isdigit() for c in user_input):
        return

    await message.answer("⏳ Обрабатываю...")

    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, message.from_user.id,
            message.from_user.username, message.from_user.first_name
        )
        categories = await category_manager.get_user_categories(session, user.id)

    if not categories:
        await message.answer(
            "❌ У вас нет категорий.\n\n"
            "Сначала создайте категории через команду /categories"
        )
        return

    result = await _ai_processor.extract_expense(user_input, categories)
    if not result:
        await message.answer(
            "❌ Не удалось распознать расход.\n\n"
            "Пожалуйста, укажите сумму и описание.\n"
            "Пример: \"500 рублей на обед\""
        )
        return

    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, message.from_user.id,
            message.from_user.username, message.from_user.first_name
        )
        c = await currency_manager.get_currency_symbol_for_user(session, message.from_user.id)
        await expense_manager.add_expense(
            session, user.id, result['amount'],
            result['category'], result['description'], user_input
        )

    response = (
        f"✅ <b>Расход сохранен!</b>\n\n"
        f"💰 Сумма: {result['amount']:.0f} {c}\n"
        f"🏷️ Категория: {html_escape(result['category'])}\n"
        f"📝 Описание: {html_escape(result['description'])}"
    )
    await message.answer(response, parse_mode="HTML")


# --- Voice message handler ---

@fallback_router.message(F.content_type == "voice")
async def handle_voice_message(message: types.Message, state: FSMContext) -> None:
    """Handle voice messages for expense entry."""
    await message.answer("🎤 Обрабатываю голосовое сообщение...")

    file_id = message.voice.file_id
    file = await _bot.get_file(file_id)
    file_path = file.file_path

    os.makedirs("/tmp/voice", exist_ok=True)
    local_file_path = f"/tmp/voice/{file_id}.ogg"

    try:
        await _bot.download_file(file_path, local_file_path)
        await message.answer("🔊 Распознаю текст...")
        transcription = await _transcription_service.transcribe(local_file_path)

        if not transcription:
            await message.answer("❌ Не удалось распознать текст. Попробуйте еще раз.")
            return

        await state.update_data(transcription=transcription)
        response = (
            f"🗣️ <b>Распознанный текст:</b>\n\n"
            f"\"{html_escape(transcription)}\"\n\n"
            f"Все верно?"
        )
        await message.answer(response, parse_mode="HTML", reply_markup=get_confirmation_keyboard())
        await state.set_state(ExpenseStates.confirming_transcription)

    except Exception as e:
        logger.error(f"Error processing voice message: {e}")
        await message.answer("❌ Произошла ошибка при обработке голосового сообщения.")
    finally:
        if os.path.exists(local_file_path):
            os.remove(local_file_path)


# --- Callback handlers for expense flow ---

@router.callback_query(F.data == "confirm_transcription_true", ExpenseStates.confirming_transcription)
async def confirm_transcription_true(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle confirmation of transcription."""
    data = await state.get_data()
    transcription = data.get('transcription', '')

    if not transcription:
        await callback.message.edit_text("❌ Ошибка: текст не найден.")
        await state.clear()
        return

    await callback.message.edit_text("⏳ Извлекаю информацию о расходе...")

    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, callback.from_user.id,
            callback.from_user.username, callback.from_user.first_name
        )
        c = await currency_manager.get_currency_symbol_for_user(session, callback.from_user.id)
        categories = await category_manager.get_user_categories(session, user.id)

    if not categories:
        await callback.message.edit_text(
            "❌ У вас нет категорий.\n\nСначала создайте категории через команду /categories"
        )
        await state.clear()
        return

    result = await _ai_processor.extract_expense(transcription, categories)
    if not result:
        await callback.message.edit_text(
            "❌ Не удалось распознать расход.\n\nПопробуйте переформулировать или ввести текстом."
        )
        await state.clear()
        return

    await state.update_data(
        amount=result['amount'], category=result['category'],
        description=result['description'], raw_input=transcription
    )

    response = (
        f"📊 <b>Распознанный расход:</b>\n\n"
        f"💰 Сумма: {result['amount']:.0f} {c}\n"
        f"🏷️ Категория: {html_escape(result['category'])}\n"
        f"📝 Описание: {html_escape(result['description'])}\n\n"
        f"Сохранить?"
    )
    await callback.message.edit_text(response, parse_mode="HTML", reply_markup=get_expense_confirmation_keyboard())
    await state.set_state(ExpenseStates.correcting_expense)
    await callback.answer()


@router.callback_query(F.data == "confirm_transcription_false", ExpenseStates.confirming_transcription)
async def confirm_transcription_false(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle rejection of transcription."""
    await callback.message.edit_text(
        "✏️ <b>Введите правильный текст</b>\n\n"
        "Напишите, что именно вы потратили:\n"
        "Пример: \"500 рублей на обед\"",
        parse_mode="HTML"
    )
    await state.set_state(ExpenseStates.waiting_transcription)
    await callback.answer()


@router.callback_query(F.data == "save_expense_true", ExpenseStates.correcting_expense)
async def save_expense_true(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle confirmation to save expense."""
    data = await state.get_data()

    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, callback.from_user.id,
            callback.from_user.username, callback.from_user.first_name
        )
        c = await currency_manager.get_currency_symbol_for_user(session, callback.from_user.id)
        await expense_manager.add_expense(
            session, user.id, data['amount'],
            data['category'], data['description'], data.get('raw_input', '')
        )

    response = (
        f"✅ <b>Расход сохранен!</b>\n\n"
        f"💰 Сумма: {data['amount']:.0f} {c}\n"
        f"🏷️ Категория: {html_escape(data['category'])}\n"
        f"📝 Описание: {html_escape(data['description'])}"
    )
    await callback.message.edit_text(response, parse_mode="HTML")
    await state.clear()
    await callback.answer()


@router.callback_query(F.data == "save_expense_false", ExpenseStates.correcting_expense)
async def save_expense_false(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle rejection of expense - show category keyboard."""
    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, callback.from_user.id,
            callback.from_user.username, callback.from_user.first_name
        )
        categories = await category_manager.get_user_categories(session, user.id)

    await callback.message.edit_text(
        "🏷️ <b>Выберите правильную категорию:</b>",
        parse_mode="HTML",
        reply_markup=get_category_keyboard(categories)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("category_"), ExpenseStates.correcting_expense)
async def select_category(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle category selection and save expense."""
    category = callback.data.replace("category_", "")
    data = await state.get_data()
    data['category'] = category
    await state.update_data(category=category)

    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, callback.from_user.id,
            callback.from_user.username, callback.from_user.first_name
        )
        c = await currency_manager.get_currency_symbol_for_user(session, callback.from_user.id)
        await expense_manager.add_expense(
            session, user.id, data['amount'],
            category, data['description'], data.get('raw_input', '')
        )

    response = (
        f"✅ <b>Расход сохранен!</b>\n\n"
        f"💰 Сумма: {data['amount']:.0f} {c}\n"
        f"🏷️ Категория: {category}\n"
        f"📝 Описание: {data['description']}"
    )
    await callback.message.edit_text(response, parse_mode="HTML")
    await state.clear()
    await callback.answer()


# --- Category report callback (from /category inline keyboard) ---

@router.callback_query(F.data.startswith("catrpt_"))
async def category_report_callback(callback: types.CallbackQuery) -> None:
    """Handle category report selection from /category inline keyboard."""
    category_name = callback.data.replace("catrpt_", "")

    async with async_session_maker() as session:
        user = await get_or_create_user(session, callback.from_user.id)
        categories = await category_manager.get_user_categories(session, user.id)

    if category_name not in categories:
        await callback.message.edit_text("❌ Категория не найдена.")
        await callback.answer()
        return

    async with async_session_maker() as session:
        user = await get_or_create_user(session, callback.from_user.id)
        c = await currency_manager.get_currency_symbol_for_user(session, callback.from_user.id)
        expenses = await expense_manager.get_expenses_by_category(session, user.id, category_name)

    if not expenses:
        await callback.message.edit_text(
            f"📭 Расходов в категории '{html_escape(category_name)}' нет.",
            parse_mode="HTML",
            reply_markup=get_category_report_keyboard(categories)
        )
        await callback.answer()
        return

    total = sum(e.amount for e in expenses)
    response = f"📊 <b>Расходы: {html_escape(category_name)}</b>\n💰 Всего: {total:.2f} {c}\n📝 Записей: {len(expenses)}\n\n"

    for expense in expenses[:20]:
        date_str = expense.created_at.strftime("%d.%m")
        response += f"• {date_str} - {expense.amount:.0f} {c}\n"
        if expense.description:
            response += f"  └ {html_escape(expense.description)}\n"

    await callback.message.edit_text(
        response, parse_mode="HTML",
        reply_markup=get_category_report_keyboard(categories)
    )
    await callback.answer()


# --- Manual text input after voice correction ---

@router.message(ExpenseStates.waiting_transcription)
async def handle_manual_input(message: types.Message, state: FSMContext) -> None:
    """Handle manual text input after user rejected transcription."""
    user_input = message.text.strip()
    await message.answer("⏳ Обрабатываю...")

    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, message.from_user.id,
            message.from_user.username, message.from_user.first_name
        )
        c = await currency_manager.get_currency_symbol_for_user(session, message.from_user.id)
        categories = await category_manager.get_user_categories(session, user.id)

    if not categories:
        await message.answer(
            "❌ У вас нет категорий.\n\nСначала создайте категории через команду /categories"
        )
        await state.clear()
        return

    result = await _ai_processor.extract_expense(user_input, categories)
    if not result:
        await message.answer(
            "❌ Не удалось распознать расход.\n\n"
            "Пожалуйста, укажите сумму и описание.\n"
            "Пример: \"500 рублей на обед\""
        )
        await state.clear()
        return

    await state.update_data(
        amount=result['amount'], category=result['category'],
        description=result['description'], raw_input=user_input
    )

    response = (
        f"📊 <b>Распознанный расход:</b>\n\n"
        f"💰 Сумма: {result['amount']:.0f} {c}\n"
        f"🏷️ Категория: {result['category']}\n"
        f"📝 Описание: {result['description']}\n\n"
        f"Сохранить?"
    )
    await message.answer(response, parse_mode="HTML", reply_markup=get_expense_confirmation_keyboard())
    await state.set_state(ExpenseStates.correcting_expense)

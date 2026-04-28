"""Timezone handlers: /timezone command and callbacks."""

from aiogram import Router, F, types
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import InlineKeyboardMarkup

from db.engine import async_session_maker
from managers.user import get_or_create_user
from services.timezone import timezone_manager
from keyboards.timezone import get_timezone_offset_keyboard, get_timezone_city_keyboard
from states import TimezoneStates

router = Router()


@router.message(Command("timezone"))
async def cmd_timezone(message: types.Message, state: FSMContext) -> None:
    """Handle /timezone command - show current timezone and selection."""
    async with async_session_maker() as session:
        user = await get_or_create_user(session, message.from_user.id)
        tz = await timezone_manager.get_timezone_for_user(session, message.from_user.id)

    from datetime import datetime
    now = datetime.now(tz)

    await message.answer(
        f"🌍 <b>Часовой пояс</b>\n\n"
        f"📌 Текущий пояс: <code>{tz.key}</code>\n"
        f"🕐 Местное время: {now.strftime('%H:%M %d.%m.%Y')}\n\n"
        f"Выберите ваш часовой пояс (сначала UTC-смещение):",
        parse_mode="HTML",
        reply_markup=get_timezone_offset_keyboard()
    )
    await state.set_state(TimezoneStates.selecting_offset)


@router.callback_query(F.data.startswith("tz_offset_"), TimezoneStates.selecting_offset)
async def tz_select_offset(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle UTC offset selection - show cities in that offset."""
    offset = callback.data.replace("tz_offset_", "")
    tz_groups = timezone_manager.get_available_timezones()
    timezones = tz_groups.get(offset, [])

    if not timezones:
        await callback.message.edit_text("❌ Нет доступных часовых поясов для этого смещения.")
        await callback.answer()
        return

    await state.update_data(selected_offset=offset)
    await callback.message.edit_text(
        f"🌍 <b>Смещение: {offset}</b>\n\nВыберите город/регион:",
        parse_mode="HTML",
        reply_markup=get_timezone_city_keyboard(offset, timezones)
    )
    await state.set_state(TimezoneStates.selecting_timezone)
    await callback.answer()


@router.callback_query(F.data.startswith("tz_select_"), TimezoneStates.selecting_timezone)
async def tz_select_city(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle timezone city selection - save to database."""
    tz_name = callback.data.replace("tz_select_", "")

    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, callback.from_user.id,
            callback.from_user.username, callback.from_user.first_name
        )
        await timezone_manager.set_timezone_for_user(session, callback.from_user.id, tz_name)

        # Verify
        from datetime import datetime
        tz = await timezone_manager.get_timezone_for_user(session, callback.from_user.id)
        now = datetime.now(tz)

    await callback.message.edit_text(
        f"✅ <b>Часовой пояс установлен!</b>\n\n"
        f"📌 Пояс: <code>{tz_name}</code>\n"
        f"🕐 Текущее время: {now.strftime('%H:%M %d.%m.%Y')}",
        parse_mode="HTML"
    )
    await state.clear()
    await callback.answer()


@router.callback_query(F.data == "tz_back_offsets", TimezoneStates.selecting_timezone)
async def tz_back_offsets(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Return to UTC offset selection."""
    await callback.message.edit_text(
        "🌍 <b>Выберите UTC-смещение:</b>",
        parse_mode="HTML",
        reply_markup=get_timezone_offset_keyboard()
    )
    await state.set_state(TimezoneStates.selecting_offset)
    await callback.answer()


@router.callback_query(F.data == "tz_cancel")
async def tz_cancel(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Cancel timezone selection."""
    await callback.message.edit_text("❌ Выбор часового пояса отменен.", reply_markup=InlineKeyboardMarkup(inline_keyboard=[]))
    await state.clear()
    await callback.answer()

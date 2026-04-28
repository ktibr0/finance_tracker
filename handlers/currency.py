"""Currency handlers: /currency command and callbacks."""

from aiogram import Router, F, types
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import InlineKeyboardMarkup

from db.engine import async_session_maker
from managers.user import get_or_create_user
from services.currency import currency_manager, CURRENCIES
from keyboards.currency import get_currency_selection_keyboard
from states import CurrencyStates

router = Router()


@router.message(Command("currency"))
async def cmd_currency(message: types.Message, state: FSMContext) -> None:
    """Handle /currency command - show current currency and selection."""
    async with async_session_maker() as session:
        user = await get_or_create_user(session, message.from_user.id)
        code = await currency_manager.get_currency_for_user(session, message.from_user.id)

    symbol, name = CURRENCIES.get(code, ("₽", "Рубли"))
    await message.answer(
        f"💱 <b>Валюта</b>\n\n"
        f"📌 Текущая валюта: {symbol} {name}\n\n"
        f"Выберите валюту:",
        parse_mode="HTML",
        reply_markup=get_currency_selection_keyboard()
    )
    await state.set_state(CurrencyStates.selecting_currency)


@router.callback_query(
    F.data.in_({"cur_RUB", "cur_USD", "cur_KRW"}),
    CurrencyStates.selecting_currency
)
async def cur_select(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle currency selection - save to database."""
    code = callback.data.replace("cur_", "")

    symbol, name = CURRENCIES[code]

    async with async_session_maker() as session:
        await get_or_create_user(
            session, callback.from_user.id,
            callback.from_user.username, callback.from_user.first_name
        )
        await currency_manager.set_currency_for_user(session, callback.from_user.id, code)

    await callback.message.edit_text(
        f"✅ <b>Валюта установлена!</b>\n\n"
        f"💱 {symbol} {name}",
        parse_mode="HTML"
    )
    await state.clear()
    await callback.answer()


@router.callback_query(F.data == "cur_cancel", CurrencyStates.selecting_currency)
async def cur_cancel(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Cancel currency selection."""
    await callback.message.edit_text("❌ Выбор валюты отменен.", reply_markup=InlineKeyboardMarkup(inline_keyboard=[]))
    await state.clear()
    await callback.answer()

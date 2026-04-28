"""Inline keyboards for currency selection."""

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from services.currency import CURRENCIES


def get_currency_selection_keyboard() -> InlineKeyboardMarkup:
    """Create inline keyboard for currency selection."""
    buttons = []
    for code, (symbol, name) in CURRENCIES.items():
        buttons.append([
            InlineKeyboardButton(
                text=f"{symbol} {name}",
                callback_data=f"cur_{code}"
            )
        ])
    buttons.append([
        InlineKeyboardButton(text="❌ Отмена", callback_data="cur_cancel")
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

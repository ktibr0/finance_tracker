"""Inline keyboards for income management."""

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from managers.income import DEFAULT_INCOME_SOURCES


def get_income_source_keyboard() -> InlineKeyboardMarkup:
    """Create inline keyboard for selecting income source."""
    buttons = []
    row = []
    for i, source in enumerate(DEFAULT_INCOME_SOURCES):
        row.append(InlineKeyboardButton(
            text=source,
            callback_data=f"income_source_{source}"
        ))
        if len(row) == 2 or i == len(DEFAULT_INCOME_SOURCES) - 1:
            buttons.append(row)
            row = []
    buttons.append([
        InlineKeyboardButton(text="❌ Отмена", callback_data="income_cancel")
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_income_confirmation_keyboard() -> InlineKeyboardMarkup:
    """Create inline keyboard for income confirmation."""
    buttons = [
        [
            InlineKeyboardButton(text="✓ Сохранить", callback_data="income_save"),
            InlineKeyboardButton(text="✗ Отмена", callback_data="income_cancel")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_income_list_keyboard(incomes: list, currency: str = "₽") -> InlineKeyboardMarkup:
    """Create inline keyboard with list of incomes for deletion."""
    buttons = []
    for income in incomes[:10]:
        source = income.source or "Другое"
        buttons.append([
            InlineKeyboardButton(
                text=f"{income.amount:.0f} {currency} — {source} ({income.created_at.strftime('%d.%m')})",
                callback_data=f"delete_income_{income.id}"
            )
        ])
    buttons.append([
        InlineKeyboardButton(text="❌ Закрыть", callback_data="income_cancel")
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

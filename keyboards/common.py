"""Common inline keyboards for confirmations."""

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def get_confirmation_keyboard() -> InlineKeyboardMarkup:
    """Create inline keyboard for transcription confirmation."""
    buttons = [
        [
            InlineKeyboardButton(text="✓ Верно", callback_data="confirm_transcription_true"),
            InlineKeyboardButton(text="✗ Изменить", callback_data="confirm_transcription_false")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_expense_confirmation_keyboard() -> InlineKeyboardMarkup:
    """Create inline keyboard for expense confirmation."""
    buttons = [
        [
            InlineKeyboardButton(text="✓ Сохранить", callback_data="save_expense_true"),
            InlineKeyboardButton(text="✗ Изменить", callback_data="save_expense_false")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

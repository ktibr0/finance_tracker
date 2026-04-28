"""Inline keyboards for chart generation."""

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def get_chart_period_keyboard() -> InlineKeyboardMarkup:
    """Create inline keyboard for chart period selection."""
    buttons = [
        [
            InlineKeyboardButton(text="📅 Неделя", callback_data="chart_period_week"),
            InlineKeyboardButton(text="📆 Месяц", callback_data="chart_period_month")
        ],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="chart_cancel")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_chart_type_keyboard() -> InlineKeyboardMarkup:
    """Create inline keyboard for chart type selection."""
    buttons = [
        [
            InlineKeyboardButton(text="📊 Гистограмма", callback_data="chart_type_bar"),
            InlineKeyboardButton(text="📈 Линия", callback_data="chart_type_line")
        ],
        [InlineKeyboardButton(text="🥧 Круговая", callback_data="chart_type_pie")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="chart_back_period")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

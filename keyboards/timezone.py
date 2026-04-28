"""Inline keyboards for timezone selection."""

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def get_timezone_offset_keyboard() -> InlineKeyboardMarkup:
    """Create inline keyboard for UTC offset selection."""
    offsets = [
        "UTC-12:00", "UTC-11:00", "UTC-10:00", "UTC-09:00", "UTC-08:00",
        "UTC-07:00", "UTC-06:00", "UTC-05:00", "UTC-04:00", "UTC-03:00",
        "UTC-02:00", "UTC-01:00", "UTC+00:00", "UTC+01:00", "UTC+02:00",
        "UTC+03:00", "UTC+04:00", "UTC+05:00", "UTC+05:30", "UTC+06:00",
        "UTC+07:00", "UTC+08:00", "UTC+09:00", "UTC+10:00", "UTC+11:00",
        "UTC+12:00",
    ]
    buttons = []
    row = []
    for i, offset in enumerate(offsets):
        row.append(InlineKeyboardButton(
            text=offset,
            callback_data=f"tz_offset_{offset}"
        ))
        if len(row) == 3 or i == len(offsets) - 1:
            buttons.append(row)
            row = []
    buttons.append([
        InlineKeyboardButton(text="❌ Отмена", callback_data="tz_cancel")
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_timezone_city_keyboard(offset: str, timezones: list) -> InlineKeyboardMarkup:
    """Create inline keyboard for city/timezone selection within an offset group."""
    buttons = []
    for tz_name in timezones:
        # Show shorter name
        display_name = tz_name.split('/')[-1].replace('_', ' ')
        buttons.append([
            InlineKeyboardButton(
                text=display_name,
                callback_data=f"tz_select_{tz_name}"
            )
        ])
    buttons.append([
        InlineKeyboardButton(text="◀️ Назад", callback_data="tz_back_offsets")
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

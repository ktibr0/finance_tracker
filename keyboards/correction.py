"""Inline keyboards for expense/income correction flow."""

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def get_correction_type_keyboard() -> InlineKeyboardMarkup:
    """Create inline keyboard for selecting correction type (expense/income)."""
    buttons = [
        [
            InlineKeyboardButton(text="🔴 Расходы", callback_data="corr_type_expense"),
            InlineKeyboardButton(text="🟢 Доходы", callback_data="corr_type_income"),
        ],
        [
            InlineKeyboardButton(text="❌ Отмена", callback_data="corr_cancel")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_month_keyboard(months: list) -> InlineKeyboardMarkup:
    """Create inline keyboard with month buttons.
    months: list of 'YYYY-MM' strings.
    """
    buttons = []
    row = []
    month_names = {
        '01': 'Январь', '02': 'Февраль', '03': 'Март',
        '04': 'Апрель', '05': 'Май', '06': 'Июнь',
        '07': 'Июль', '08': 'Август', '09': 'Сентябрь',
        '10': 'Октябрь', '11': 'Ноябрь', '12': 'Декабрь',
    }
    for ym in months[:12]:
        year, month = ym.split('-')
        label = f"{month_names.get(month, month)} {year}"
        row.append(InlineKeyboardButton(text=label, callback_data=f"corr_month_{ym}"))
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    buttons.append([InlineKeyboardButton(text="❌ Отмена", callback_data="corr_cancel")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_date_keyboard(dates: list) -> InlineKeyboardMarkup:
    """Create inline keyboard with date buttons.
    dates: list of 'YYYY-MM-DD' strings.
    """
    buttons = []
    row = []
    for d in dates[:15]:
        # Parse and format as DD.MM
        parts = d.split('-')
        label = f"{parts[2]}.{parts[1]}"
        row.append(InlineKeyboardButton(text=label, callback_data=f"corr_date_{d}"))
        if len(row) == 5:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    buttons.append([
        InlineKeyboardButton(text="◀️ Назад", callback_data="corr_back_months"),
        InlineKeyboardButton(text="❌ Отмена", callback_data="corr_cancel")
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_item_list_keyboard(items: list, item_type: str, currency: str = "₽") -> InlineKeyboardMarkup:
    """Create inline keyboard with transaction items.
    items: list of dicts with 'id', 'amount', 'description', 'extra' (category/source).
    item_type: 'exp' or 'inc'.
    """
    buttons = []
    sign = "-" if item_type == 'exp' else "+"
    for item in items[:10]:
        label = f"{sign}{item['amount']:.0f}{currency} — {item['description'][:30]}"
        buttons.append([
            InlineKeyboardButton(
                text=label,
                callback_data=f"corr_item_{item_type}_{item['id']}"
            )
        ])
    buttons.append([
        InlineKeyboardButton(text="◀️ Назад", callback_data="corr_back_dates"),
        InlineKeyboardButton(text="❌ Отмена", callback_data="corr_cancel")
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_correction_field_keyboard(item_type: str) -> InlineKeyboardMarkup:
    """Create inline keyboard for selecting which field to edit.
    item_type: 'exp' or 'inc'.
    """
    buttons = [
        [
            InlineKeyboardButton(text="💰 Сумма", callback_data="corr_field_amount"),
            InlineKeyboardButton(text="📝 Описание", callback_data="corr_field_description"),
        ],
    ]
    if item_type == 'exp':
        buttons.append([
            InlineKeyboardButton(text="🏷️ Категория", callback_data="corr_field_category"),
        ])
    else:
        buttons.append([
            InlineKeyboardButton(text="🏷️ Источник", callback_data="corr_field_source"),
        ])
    buttons.append([
        InlineKeyboardButton(text="📅 Дата", callback_data="corr_field_date"),
    ])
    buttons.append([
        InlineKeyboardButton(text="◀️ Назад", callback_data="corr_back_items"),
        InlineKeyboardButton(text="❌ Отмена", callback_data="corr_cancel")
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_correction_confirmation_keyboard() -> InlineKeyboardMarkup:
    """Create inline keyboard for confirming or cancelling correction."""
    buttons = [
        [
            InlineKeyboardButton(text="✓ Сохранить", callback_data="corr_save"),
            InlineKeyboardButton(text="✗ Отмена", callback_data="corr_cancel")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

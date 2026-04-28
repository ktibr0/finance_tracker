"""Inline keyboards for category management."""

from typing import List, Optional

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

CATEGORIES = [
    "Еда", "Транспорт", "Развлечения", "Аренда", "Комм.услуги",
    "Здоровье", "Образование", "Красота", "Одежда", "Другие"
]


def get_category_keyboard(categories: Optional[List[str]] = None) -> InlineKeyboardMarkup:
    """Create inline keyboard with all categories."""
    if categories is None:
        categories = CATEGORIES

    buttons = []
    row = []
    for i, category in enumerate(categories):
        row.append(InlineKeyboardButton(
            text=category,
            callback_data=f"category_{category}"
        ))
        if len(row) == 2 or i == len(categories) - 1:
            buttons.append(row)
            row = []
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_category_report_keyboard(categories: Optional[List[str]] = None) -> InlineKeyboardMarkup:
    """Create inline keyboard for /category report selection (catrpt_ prefix)."""
    if categories is None:
        categories = CATEGORIES

    buttons = []
    row = []
    for i, category in enumerate(categories):
        row.append(InlineKeyboardButton(
            text=category,
            callback_data=f"catrpt_{category}"
        ))
        if len(row) == 2 or i == len(categories) - 1:
            buttons.append(row)
            row = []
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_category_management_keyboard() -> InlineKeyboardMarkup:
    """Create inline keyboard for category management main menu."""
    buttons = [
        [
            InlineKeyboardButton(text="➕ Добавить", callback_data="categories_add"),
            InlineKeyboardButton(text="✏️ Редактировать", callback_data="categories_edit")
        ],
        [
            InlineKeyboardButton(text="🗑️ Удалить", callback_data="categories_delete"),
            InlineKeyboardButton(text="❌ Закрыть", callback_data="categories_cancel")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_categories_list_keyboard(
    categories, prefix: str
) -> InlineKeyboardMarkup:
    """Create inline keyboard with list of categories."""
    buttons = []
    row = []
    for i, category in enumerate(categories):
        row.append(InlineKeyboardButton(
            text=category.name,
            callback_data=f"{prefix}_{category.id}"
        ))
        if len(row) == 2 or i == len(categories) - 1:
            buttons.append(row)
            row = []
    buttons.append([
        InlineKeyboardButton(text="◀️ Назад", callback_data="categories_main")
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_confirm_delete_keyboard(category_id: int) -> InlineKeyboardMarkup:
    """Create inline keyboard for delete confirmation."""
    buttons = [
        [
            InlineKeyboardButton(
                text="✅ Да, удалить",
                callback_data=f"confirm_delete_{category_id}"
            ),
            InlineKeyboardButton(text="❌ Отмена", callback_data="categories_main")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

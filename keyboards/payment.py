"""Inline keyboards for scheduled payment management."""

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def get_payment_type_keyboard() -> InlineKeyboardMarkup:
    """Create inline keyboard for selecting payment type (expense/income)."""
    buttons = [
        [
            InlineKeyboardButton(text="🔴 Расход", callback_data="payment_type_expense"),
            InlineKeyboardButton(text="🟢 Доход", callback_data="payment_type_income"),
        ],
        [
            InlineKeyboardButton(text="❌ Отмена", callback_data="payment_cancel")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_payment_period_keyboard() -> InlineKeyboardMarkup:
    """Create inline keyboard for selecting payment period."""
    buttons = [
        [
            InlineKeyboardButton(text="📅 Разовый", callback_data="payment_period_once"),
            InlineKeyboardButton(text="📆 Ежедневно", callback_data="payment_period_daily")
        ],
        [
            InlineKeyboardButton(text="📊 Еженедельно", callback_data="payment_period_weekly"),
            InlineKeyboardButton(text="🗓️ Ежемесячно", callback_data="payment_period_monthly")
        ],
        [
            InlineKeyboardButton(text="🔄 Ежегодно", callback_data="payment_period_yearly"),
        ],
        [
            InlineKeyboardButton(text="❌ Отмена", callback_data="payment_cancel")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_payment_confirmation_keyboard() -> InlineKeyboardMarkup:
    """Create inline keyboard for payment confirmation."""
    buttons = [
        [
            InlineKeyboardButton(text="✓ Сохранить", callback_data="payment_save"),
            InlineKeyboardButton(text="✗ Отмена", callback_data="payment_cancel")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_payment_list_keyboard(payments: list, currency: str = "₽") -> InlineKeyboardMarkup:
    """Create inline keyboard with list of payments for management."""
    buttons = []
    for payment in payments[:10]:
        status = "✅" if payment.is_active else "❌"
        period_map = {
            'daily': 'ежедн.',
            'weekly': 'еженед.',
            'monthly': 'ежемес.',
            'yearly': 'ежегод.',
            None: 'разовый'
        }
        period_text = period_map.get(payment.period, payment.period or 'разовый')
        is_expense = getattr(payment, 'payment_type', 'expense') == 'expense'
        sign = "-" if is_expense else "+"
        dot = "🔴" if is_expense else "🟢"
        buttons.append([
            InlineKeyboardButton(
                text=f"{status} {dot} {sign}{payment.amount:.0f}{currency} — {payment.description} ({period_text})",
                callback_data=f"manage_payment_{payment.id}"
            )
        ])
    buttons.append([
        InlineKeyboardButton(text="➕ Добавить операцию", callback_data="payment_add"),
        InlineKeyboardButton(text="❌ Закрыть", callback_data="payment_close")
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_payment_manage_keyboard(payment_id: int) -> InlineKeyboardMarkup:
    """Create inline keyboard for managing a specific payment."""
    buttons = [
        [
            InlineKeyboardButton(text="⏸️ Деактивировать", callback_data=f"payment_deactivate_{payment_id}"),
            InlineKeyboardButton(text="🗑️ Удалить", callback_data=f"payment_delete_{payment_id}")
        ],
        [
            InlineKeyboardButton(text="✏️ Редактировать", callback_data=f"payment_edit_{payment_id}")
        ],
        [
            InlineKeyboardButton(text="◀️ Назад", callback_data="payment_back_list")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_reminder_keyboard(payment_id: int, is_income: bool = False) -> InlineKeyboardMarkup:
    """Create inline keyboard for payment reminder with 'Record' button."""
    action = "Записать доход" if is_income else "Записать расход"
    buttons = [
        [
            InlineKeyboardButton(
                text=f"💰 {action}",
                callback_data=f"record_payment_{payment_id}"
            )
        ],
        [
            InlineKeyboardButton(text="⏭️ Пропустить", callback_data=f"skip_payment_{payment_id}")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_payment_edit_field_keyboard(payment_type: str) -> InlineKeyboardMarkup:
    """Create inline keyboard for selecting which field to edit on a scheduled payment.
    payment_type: 'expense' or 'income'.
    """
    cat_label = "🏷️ Источник" if payment_type == 'income' else "🏷️ Категория"
    buttons = [
        [
            InlineKeyboardButton(text="💰 Сумма", callback_data="pedit_field_amount"),
            InlineKeyboardButton(text="📝 Описание", callback_data="pedit_field_description"),
        ],
        [
            InlineKeyboardButton(text=cat_label, callback_data="pedit_field_category"),
            InlineKeyboardButton(text="📅 Дата", callback_data="pedit_field_date"),
        ],
        [
            InlineKeyboardButton(text="🔄 Периодичность", callback_data="pedit_field_period"),
            InlineKeyboardButton(text="📌 Тип", callback_data="pedit_field_type"),
        ],
        [
            InlineKeyboardButton(text="❌ Отмена", callback_data="pedit_cancel")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_payment_edit_confirmation_keyboard() -> InlineKeyboardMarkup:
    """Create inline keyboard for confirming payment edit."""
    buttons = [
        [
            InlineKeyboardButton(text="✓ Сохранить", callback_data="pedit_save"),
            InlineKeyboardButton(text="✗ Отмена", callback_data="pedit_cancel")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

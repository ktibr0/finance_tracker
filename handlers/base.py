"""/start and /help command handlers."""

from aiogram import Router, types
from aiogram.filters import Command

from db.engine import async_session_maker
from managers.user import get_or_create_user
from managers.category import category_manager

router = Router()


@router.message(Command("start"))
async def cmd_start(message: types.Message) -> None:
    """Handle /start command."""
    async with async_session_maker() as session:
        user = await get_or_create_user(session, message.from_user.id)
        categories = await category_manager.get_user_categories(session, user.id)

    welcome_text = (
        "👋 Привет! Я бот для учета расходов.\n\n"
        "📝 <b>Как пользоваться:</b>\n"
        "• Просто отправь сумму и описание (например: \"500 рублей на кофе\")\n"
        "• Или отправь голосовое сообщение\n\n"
        "📊 <b>Команды:</b>\n"
        "/today - Расходы за сегодня\n"
        "/week - Расходы за неделю\n"
        "/month - Расходы за месяц\n"
        "/category &lt;категория&gt; - Расходы по категории\n"
        "/stats - Статистика по категориям\n"
        "/chart - Графики расходов\n"
        "/export - Экспорт в PDF\n"
        "/categories - Управление категориями\n"
        "/income - Добавить доход\n"
        "/incomes - Доходы за месяц\n"
        "/balance - Баланс за месяц\n"
        "/payments - Плановые операции\n"
        "/correct - Корректировка записей\n"
        "/timezone - Часовой пояс\n"
        "/currency - Валюта\n\n"
        f"🏷️ <b>Категории:</b> {', '.join(categories) if categories else 'Не заданы'}"
    )
    await message.answer(welcome_text, parse_mode="HTML")


@router.message(Command("help"))
async def cmd_help(message: types.Message) -> None:
    """Handle /help command."""
    async with async_session_maker() as session:
        user = await get_or_create_user(session, message.from_user.id)
        categories = await category_manager.get_user_categories(session, user.id)

    help_text = (
        "📖 <b>Справка по боту</b>\n\n"
        "<b>Добавление расхода:</b>\n"
        "• Текст: \"500 на обед\" или \"Потратил 1500 рублей на такси\"\n"
        "• Голосовое: просто скажи сумму и описание\n\n"
        "<b>Просмотр расходов:</b>\n"
        "/today — Расходы за сегодня\n"
        "/week — Расходы за эту неделю\n"
        "/month — Расходы за этот месяц\n"
        "/category &lt;категория&gt; — Расходы по конкретной категории\n\n"
        "<b>Статистика и графики:</b>\n"
        "/stats — Сводка расходов по категориям за месяц\n"
        "/chart — Графики расходов (гистограмма, линия, круговая)\n\n"
        "<b>Доходы и баланс:</b>\n"
        "/income — Добавить доход\n"
        "/incomes — Список доходов за месяц\n"
        "/balance — Баланс (доходы минус расходы) за месяц\n\n"
        "<b>Плановые операции:</b>\n"
        "/payments — Управление плановыми операциями и напоминаниями\n\n"
        "<b>Корректировка:</b>\n"
        "/correct — Редактирование ранее записанных расходов и доходов\n\n"
        "<b>Отчёты:</b>\n"
        "/export — Скачать все расходы и доходы в PDF\n"
        "/budget — Бюджетный отчёт на месяц (план/факт)\n\n"
        "<b>Управление категориями:</b>\n"
        "/categories — Создание, переименование и удаление категорий\n\n"
        "<b>Настройки:</b>\n"
        "/timezone — Установить часовой пояс\n"
        "/currency — Выбрать валюту отображения (₽, $, ₩)\n\n"
        f"<b>Доступные категории:</b>\n{', '.join(categories) if categories else 'Не заданы'}"
    )
    await message.answer(help_text, parse_mode="HTML")

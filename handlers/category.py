"""Category management handlers: /categories and all category callbacks."""

from html import escape as html_escape

from aiogram import Router, F, types
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from sqlalchemy import select

from db.engine import async_session_maker
from db.models import Category, Expense
from managers.user import get_or_create_user
from managers.category import category_manager
from services.currency import currency_manager
from keyboards.category import (
    get_category_management_keyboard, get_categories_list_keyboard,
    get_confirm_delete_keyboard
)
from states import CategoryStates

router = Router()


@router.message(Command("categories"))
async def cmd_categories(message: types.Message, state: FSMContext) -> None:
    """Handle /categories command."""
    async with async_session_maker() as session:
        user = await get_or_create_user(session, message.from_user.id)
        categories = await category_manager.get_all_categories(session, user.id)

    if not categories:
        await message.answer("❌ У вас пока нет категорий.")
        return

    category_names = [c.name for c in categories]
    response = (
        f"📊 <b>Управление категориями</b>\n\n"
        f"🏷️ <b>Ваши категории:</b>\n{', '.join(category_names)}\n\n"
        f"Выберите действие:"
    )
    await message.answer(response, parse_mode="HTML", reply_markup=get_category_management_keyboard())
    await state.set_state(CategoryStates.main_menu)


@router.callback_query(F.data == "categories_add", CategoryStates.main_menu)
async def categories_add(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle add category button."""
    await callback.message.edit_text(
        "✏️ <b>Новая категория</b>\n\nВведите название новой категории:",
        parse_mode="HTML"
    )
    await state.set_state(CategoryStates.adding_name)
    await callback.answer()


@router.message(CategoryStates.adding_name)
async def categories_add_name(message: types.Message, state: FSMContext) -> None:
    """Handle new category name input."""
    name = message.text.strip()
    if len(name) < 2 or len(name) > 50:
        await message.answer("❌ Название должно быть от 2 до 50 символов.\nПопробуйте еще раз:")
        return

    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, message.from_user.id,
            message.from_user.username, message.from_user.first_name
        )
        existing = await category_manager.get_category_by_name(session, user.id, name)
        if existing:
            await message.answer(f"❌ Категория '{html_escape(name)}' уже существует.\nВведите другое название:")
            return
        await category_manager.create_category(session, user.id, name)
        categories = await category_manager.get_all_categories(session, user.id)

    category_names = [c.name for c in categories]
    response = (
        f"✅ Категория '<b>{html_escape(name)}</b>' добавлена!\n\n"
        f"🏷️ <b>Ваши категории:</b>\n{', '.join(category_names)}\n\n"
        f"Выберите действие:"
    )
    await message.answer(response, parse_mode="HTML", reply_markup=get_category_management_keyboard())
    await state.set_state(CategoryStates.main_menu)


@router.callback_query(F.data == "categories_edit", CategoryStates.main_menu)
async def categories_edit(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle edit category button."""
    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, callback.from_user.id,
            callback.from_user.username, callback.from_user.first_name
        )
        categories = await category_manager.get_all_categories(session, user.id)

    if not categories:
        await callback.message.edit_text("❌ У вас пока нет категорий.")
        await state.clear()
        await callback.answer()
        return

    await callback.message.edit_text(
        "✏️ <b>Выберите категорию для редактирования:</b>",
        parse_mode="HTML",
        reply_markup=get_categories_list_keyboard(categories, "edit_category")
    )
    await state.set_state(CategoryStates.editing_select)
    await callback.answer()


@router.callback_query(F.data.startswith("edit_category_"), CategoryStates.editing_select)
async def edit_category_select(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle category selection for editing."""
    category_id = int(callback.data.replace("edit_category_", ""))
    await state.update_data(editing_category_id=category_id)
    await callback.message.edit_text(
        "✏️ <b>Введите новое название категории:</b>",
        parse_mode="HTML"
    )
    await state.set_state(CategoryStates.editing_name)
    await callback.answer()


@router.message(CategoryStates.editing_name)
async def edit_category_name(message: types.Message, state: FSMContext) -> None:
    """Handle new category name input for editing."""
    new_name = message.text.strip()
    if len(new_name) < 2 or len(new_name) > 50:
        await message.answer("❌ Название должно быть от 2 до 50 символов.\nПопробуйте еще раз:")
        return

    data = await state.get_data()
    category_id = data.get('editing_category_id')

    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, message.from_user.id,
            message.from_user.username, message.from_user.first_name
        )
        existing = await category_manager.get_category_by_name(session, user.id, new_name)
        if existing and existing.id != category_id:
            await message.answer(f"❌ Категория '{html_escape(new_name)}' уже существует.\nВведите другое название:")
            return
        await category_manager.update_category(session, category_id, user.id, new_name)
        categories = await category_manager.get_all_categories(session, user.id)

    category_names = [c.name for c in categories]
    response = (
        f"✅ Категория переименована в '<b>{html_escape(new_name)}</b>'!\n\n"
        f"🏷️ <b>Ваши категории:</b>\n{', '.join(category_names)}\n\n"
        f"Выберите действие:"
    )
    await message.answer(response, parse_mode="HTML", reply_markup=get_category_management_keyboard())
    await state.set_state(CategoryStates.main_menu)


@router.callback_query(F.data == "categories_delete", CategoryStates.main_menu)
async def categories_delete(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle delete category button."""
    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, callback.from_user.id,
            callback.from_user.username, callback.from_user.first_name
        )
        categories = await category_manager.get_all_categories(session, user.id)

    if not categories:
        await callback.message.edit_text("❌ У вас пока нет категорий.")
        await state.clear()
        await callback.answer()
        return

    await callback.message.edit_text(
        "🗑️ <b>Выберите категорию для удаления:</b>",
        parse_mode="HTML",
        reply_markup=get_categories_list_keyboard(categories, "delete_category")
    )
    await state.set_state(CategoryStates.deleting_select)
    await callback.answer()


@router.callback_query(F.data.startswith("delete_category_"), CategoryStates.deleting_select)
async def delete_category_select(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle category selection for deletion."""
    category_id = int(callback.data.replace("delete_category_", ""))

    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, callback.from_user.id,
            callback.from_user.username, callback.from_user.first_name
        )
        c = await currency_manager.get_currency_symbol_for_user(session, callback.from_user.id)
        category = await session.get(Category, category_id)
        result = await session.execute(
            select(Expense).where(
                Expense.user_id == user.id,
                Expense.category == category.name
            )
        )
        expenses = list(result.scalars().all())
        total_amount = sum(e.amount for e in expenses)
        count = len(expenses)

    if not category:
        await callback.message.edit_text("❌ Категория не найдена.")
        await state.clear()
        await callback.answer()
        return

    await state.update_data(deleting_category_id=category_id)
    stats_text = f"\n📊 <b>Статистика:</b>\n💰 Всего потрачено: {total_amount:.0f} {c}\n📝 Записей: {count}" if count > 0 else ""

    await callback.message.edit_text(
        f"⚠️ <b>Удалить категорию '{html_escape(category.name)}'?</b>\n\n"
        f"{stats_text}\n\n"
        "Все расходы с этой категорией останутся в истории, но сама категория будет удалена.",
        parse_mode="HTML",
        reply_markup=get_confirm_delete_keyboard(category_id)
    )
    await state.set_state(CategoryStates.deleting_confirm)
    await callback.answer()


@router.callback_query(F.data.startswith("confirm_delete_"), CategoryStates.deleting_confirm)
async def confirm_delete(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle confirmed category deletion."""
    category_id = int(callback.data.replace("confirm_delete_", ""))

    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, callback.from_user.id,
            callback.from_user.username, callback.from_user.first_name
        )
        deleted = await category_manager.delete_category(session, category_id, user.id)
        categories = await category_manager.get_all_categories(session, user.id)

    if not deleted:
        await callback.message.edit_text("❌ Не удалось удалить категорию.")
        await state.clear()
        await callback.answer()
        return

    category_names = [c.name for c in categories]
    response = (
        f"✅ Категория удалена!\n\n"
        f"🏷️ <b>Ваши категории:</b>\n{', '.join(category_names) if category_names else 'Пусто'}\n\n"
        f"Выберите действие:"
    )
    await callback.message.edit_text(
        response, parse_mode="HTML",
        reply_markup=get_category_management_keyboard() if category_names else None
    )
    await state.set_state(CategoryStates.main_menu)
    await callback.answer()


@router.callback_query(F.data == "categories_cancel", CategoryStates.main_menu)
async def categories_cancel(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle cancel button."""
    await callback.message.edit_text(
        "❌ Меню закрыто. Нажмите /categories чтобы открыть снова.",
        reply_markup=None
    )
    await state.clear()
    await callback.answer()


@router.callback_query(F.data == "categories_main")
async def categories_main(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle return to main menu."""
    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, callback.from_user.id,
            callback.from_user.username, callback.from_user.first_name
        )
        categories = await category_manager.get_all_categories(session, user.id)

    category_names = [c.name for c in categories]
    response = (
        f"📊 <b>Управление категориями</b>\n\n"
        f"🏷️ <b>Ваши категории:</b>\n{', '.join(category_names) if category_names else 'Пусто'}\n\n"
        f"Выберите действие:"
    )
    await callback.message.edit_text(
        response, parse_mode="HTML",
        reply_markup=get_category_management_keyboard()
    )
    await state.set_state(CategoryStates.main_menu)
    await callback.answer()

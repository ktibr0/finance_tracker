"""Category management - CRUD operations for expense categories."""

import logging
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Category

logger = logging.getLogger(__name__)


class CategoryManager:
    """Service for managing category operations."""

    async def get_user_categories(
        self, session: AsyncSession, user_id: int
    ) -> List[str]:
        """Get list of category names for user."""
        result = await session.execute(
            select(Category.name).where(Category.user_id == user_id)
        )
        return [row[0] for row in result.all()]

    async def add_default_categories(
        self, session: AsyncSession, user_id: int
    ) -> None:
        """Add default categories for a new user."""
        existing = await self.get_user_categories(session, user_id)
        if existing:
            return

        default_cats = [
            "Еда", "Транспорт", "Развлечения", "Аренда", "Комм.услуги",
            "Здоровье", "Образование", "Красота", "Одежда", "Другие"
        ]
        for cat_name in default_cats:
            category = Category(
                user_id=user_id,
                name=cat_name,
                is_default=True
            )
            session.add(category)
        await session.commit()
        logger.info(f"Added default categories for user {user_id}")

    async def create_category(
        self, session: AsyncSession, user_id: int, name: str
    ) -> Category:
        """Create a new category."""
        category = Category(user_id=user_id, name=name)
        session.add(category)
        await session.commit()
        await session.refresh(category)
        return category

    async def update_category(
        self, session: AsyncSession, category_id: int,
        user_id: int, new_name: str
    ) -> Optional[Category]:
        """Update category name."""
        result = await session.execute(
            select(Category).where(
                Category.id == category_id,
                Category.user_id == user_id
            )
        )
        category = result.scalar_one_or_none()
        if category:
            category.name = new_name
            await session.commit()
            await session.refresh(category)
        return category

    async def delete_category(
        self, session: AsyncSession, category_id: int, user_id: int
    ) -> bool:
        """Delete a category."""
        result = await session.execute(
            select(Category).where(
                Category.id == category_id,
                Category.user_id == user_id
            )
        )
        category = result.scalar_one_or_none()
        if category:
            await session.delete(category)
            await session.commit()
            return True
        return False

    async def get_category_by_name(
        self, session: AsyncSession, user_id: int, name: str
    ) -> Optional[Category]:
        """Find category by name."""
        result = await session.execute(
            select(Category).where(
                Category.user_id == user_id,
                Category.name == name
            )
        )
        return result.scalar_one_or_none()

    async def get_all_categories(
        self, session: AsyncSession, user_id: int
    ) -> List[Category]:
        """Get all category objects for user."""
        result = await session.execute(
            select(Category).where(
                Category.user_id == user_id
            ).order_by(Category.name)
        )
        return list(result.scalars().all())


category_manager = CategoryManager()

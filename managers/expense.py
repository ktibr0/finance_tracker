"""Expense management - CRUD operations for expenses."""

from datetime import datetime
from typing import Dict, List, Optional, Any

from sqlalchemy import select, func, desc
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Expense


class ExpenseManager:
    """Service for managing expense operations."""

    async def add_expense(self, session: AsyncSession, user_id: int,
                          amount: float, category: str,
                          description: str, raw_input: str) -> Expense:
        """Add a new expense record."""
        expense = Expense(
            user_id=user_id,
            amount=amount,
            category=category,
            description=description,
            raw_input=raw_input
        )
        session.add(expense)
        await session.commit()
        await session.refresh(expense)
        return expense

    async def get_expenses_by_period(
        self, session: AsyncSession, user_id: int,
        start_date: datetime, end_date: Optional[datetime] = None
    ) -> List[Expense]:
        """Get expenses for a specific period."""
        query = select(Expense).where(
            Expense.user_id == user_id,
            Expense.created_at >= start_date
        )
        if end_date:
            query = query.where(Expense.created_at <= end_date)
        query = query.order_by(desc(Expense.created_at))
        result = await session.execute(query)
        return list(result.scalars().all())

    async def get_expenses_by_category(
        self, session: AsyncSession, user_id: int,
        category: str, limit: int = 50
    ) -> List[Expense]:
        """Get expenses for a specific category."""
        query = select(Expense).where(
            Expense.user_id == user_id,
            Expense.category == category
        ).order_by(desc(Expense.created_at)).limit(limit)
        result = await session.execute(query)
        return list(result.scalars().all())

    async def get_category_stats(
        self, session: AsyncSession, user_id: int,
        start_date: datetime, end_date: Optional[datetime] = None
    ) -> List[Dict[str, Any]]:
        """Get expense statistics grouped by category."""
        query = select(
            Expense.category,
            func.sum(Expense.amount).label('total'),
            func.count(Expense.id).label('count')
        ).where(
            Expense.user_id == user_id,
            Expense.created_at >= start_date
        )
        if end_date:
            query = query.where(Expense.created_at <= end_date)
        query = query.group_by(Expense.category).order_by(desc('total'))
        result = await session.execute(query)
        stats = []
        for row in result.all():
            stats.append({
                'category': row[0],
                'total': float(row[1]),
                'count': row[2]
            })
        return stats


    async def get_expenses_daily_by_category(
        self, session: AsyncSession, user_id: int,
        start_date: datetime, end_date: datetime
    ) -> Dict[str, Dict[int, float]]:
        """Get expenses grouped by category and day of month."""
        query = select(
            Expense.category,
            func.strftime('%d', Expense.created_at).label('day'),
            func.sum(Expense.amount).label('total')
        ).where(
            Expense.user_id == user_id,
            Expense.created_at >= start_date,
            Expense.created_at < end_date
        ).group_by(Expense.category, func.strftime('%d', Expense.created_at))
        result = await session.execute(query)
        data: Dict[str, Dict[int, float]] = {}
        for row in result.all():
            data.setdefault(row[0], {})[int(row[1])] = float(row[2])
        return data

    async def get_total_expenses_before(
        self, session: AsyncSession, user_id: int, before_date: datetime
    ) -> float:
        """Get total expenses before a given date (for starting balance)."""
        query = select(func.sum(Expense.amount)).where(
            Expense.user_id == user_id,
            Expense.created_at < before_date
        )
        result = await session.execute(query)
        total = result.scalar_one_or_none()
        return float(total) if total else 0.0


    async def get_expense_by_id(
        self, session: AsyncSession, expense_id: int, user_id: int
    ) -> Optional[Expense]:
        """Get a single expense by ID, verifying user ownership."""
        result = await session.execute(
            select(Expense).where(
                Expense.id == expense_id,
                Expense.user_id == user_id
            )
        )
        return result.scalar_one_or_none()

    async def update_expense(
        self, session: AsyncSession, expense_id: int, user_id: int,
        **fields
    ) -> Optional[Expense]:
        """Update one or more fields of an expense.
        fields keys: amount (float), category (str), description (str), created_at (datetime)
        """
        expense = await self.get_expense_by_id(session, expense_id, user_id)
        if not expense:
            return None
        for key, value in fields.items():
            if hasattr(expense, key):
                setattr(expense, key, value)
        await session.commit()
        await session.refresh(expense)
        return expense

    async def get_expenses_by_date(
        self, session: AsyncSession, user_id: int, date: datetime
    ) -> List[Expense]:
        """Get all expenses for a specific date."""
        start = date.replace(hour=0, minute=0, second=0, microsecond=0)
        end = start.replace(hour=23, minute=59, second=59, microsecond=999999)
        result = await session.execute(
            select(Expense).where(
                Expense.user_id == user_id,
                Expense.created_at >= start,
                Expense.created_at <= end
            ).order_by(desc(Expense.created_at))
        )
        return list(result.scalars().all())

    async def get_months_with_expenses(
        self, session: AsyncSession, user_id: int
    ) -> List[str]:
        """Return distinct YYYY-MM strings for months that have expenses."""
        result = await session.execute(
            select(func.strftime('%Y-%m', Expense.created_at).label('month'))
            .where(Expense.user_id == user_id)
            .group_by('month')
            .order_by(desc('month'))
        )
        return [row[0] for row in result.all()]

    async def get_dates_with_expenses(
        self, session: AsyncSession, user_id: int, year: int, month: int
    ) -> List[str]:
        """Return distinct YYYY-MM-DD strings for dates that have expenses in a given month."""
        month_str = f'{year:04d}-{month:02d}'
        result = await session.execute(
            select(func.strftime('%Y-%m-%d', Expense.created_at).label('date'))
            .where(
                Expense.user_id == user_id,
                func.strftime('%Y-%m', Expense.created_at) == month_str
            )
            .group_by('date')
            .order_by(desc('date'))
        )
        return [row[0] for row in result.all()]


expense_manager = ExpenseManager()

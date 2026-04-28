"""Income manager - CRUD operations for income records."""

from datetime import datetime
from typing import Dict, List, Optional

from sqlalchemy import select, func, desc
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Income

DEFAULT_INCOME_SOURCES = [
    "Зарплата", "Фриланс", "Подработка", "Подарок", "Инвестиции", "Другое"
]


class IncomeManager:
    """Manager for income operations."""

    async def add_income(
        self, session: AsyncSession, user_id: int,
        amount: float, source: str, description: Optional[str] = None
    ) -> Income:
        """Add a new income record."""
        income = Income(
            user_id=user_id,
            amount=amount,
            source=source,
            description=description
        )
        session.add(income)
        await session.commit()
        await session.refresh(income)
        return income

    async def get_incomes_by_period(
        self, session: AsyncSession, user_id: int,
        start_date: datetime, end_date: Optional[datetime] = None
    ) -> List[Income]:
        """Get incomes for a specific period."""
        query = select(Income).where(
            Income.user_id == user_id,
            Income.created_at >= start_date
        )
        if end_date:
            query = query.where(Income.created_at <= end_date)
        query = query.order_by(desc(Income.created_at))
        result = await session.execute(query)
        return list(result.scalars().all())

    async def get_income_stats(
        self, session: AsyncSession, user_id: int,
        start_date: datetime, end_date: Optional[datetime] = None
    ) -> List[Dict]:
        """Get income statistics grouped by source."""
        query = select(
            Income.source,
            func.sum(Income.amount).label('total'),
            func.count(Income.id).label('count')
        ).where(
            Income.user_id == user_id,
            Income.created_at >= start_date
        )
        if end_date:
            query = query.where(Income.created_at <= end_date)
        query = query.group_by(Income.source).order_by(desc('total'))
        result = await session.execute(query)
        return [
            {'source': row[0], 'total': float(row[1]), 'count': row[2]}
            for row in result.all()
        ]

    async def get_total_income(
        self, session: AsyncSession, user_id: int,
        start_date: datetime, end_date: Optional[datetime] = None
    ) -> float:
        """Get total income for a period."""
        query = select(func.sum(Income.amount)).where(
            Income.user_id == user_id,
            Income.created_at >= start_date
        )
        if end_date:
            query = query.where(Income.created_at <= end_date)
        result = await session.execute(query)
        total = result.scalar_one_or_none()
        return float(total) if total else 0.0

    async def delete_income(self, session: AsyncSession, income_id: int, user_id: int) -> bool:
        """Delete an income record."""
        result = await session.execute(
            select(Income).where(Income.id == income_id, Income.user_id == user_id)
        )
        income = result.scalar_one_or_none()
        if income:
            await session.delete(income)
            await session.commit()
            return True
        return False


    async def get_incomes_daily_by_source(
        self, session: AsyncSession, user_id: int,
        start_date: datetime, end_date: datetime
    ) -> Dict[str, Dict[int, float]]:
        """Get incomes grouped by source and day of month."""
        query = select(
            Income.source,
            func.strftime('%d', Income.created_at).label('day'),
            func.sum(Income.amount).label('total')
        ).where(
            Income.user_id == user_id,
            Income.created_at >= start_date,
            Income.created_at < end_date
        ).group_by(Income.source, func.strftime('%d', Income.created_at))
        result = await session.execute(query)
        data: Dict[str, Dict[int, float]] = {}
        for row in result.all():
            data.setdefault(row[0], {})[int(row[1])] = float(row[2])
        return data

    async def get_total_income_before(
        self, session: AsyncSession, user_id: int, before_date: datetime
    ) -> float:
        """Get total income before a given date (for starting balance)."""
        query = select(func.sum(Income.amount)).where(
            Income.user_id == user_id,
            Income.created_at < before_date
        )
        result = await session.execute(query)
        total = result.scalar_one_or_none()
        return float(total) if total else 0.0


    async def get_income_by_id(
        self, session: AsyncSession, income_id: int, user_id: int
    ) -> Optional[Income]:
        """Get a single income by ID, verifying user ownership."""
        result = await session.execute(
            select(Income).where(
                Income.id == income_id,
                Income.user_id == user_id
            )
        )
        return result.scalar_one_or_none()

    async def update_income(
        self, session: AsyncSession, income_id: int, user_id: int,
        **fields
    ) -> Optional[Income]:
        """Update one or more fields of an income.
        fields keys: amount (float), source (str), description (str), created_at (datetime)
        """
        income = await self.get_income_by_id(session, income_id, user_id)
        if not income:
            return None
        for key, value in fields.items():
            if hasattr(income, key):
                setattr(income, key, value)
        await session.commit()
        await session.refresh(income)
        return income

    async def get_incomes_by_date(
        self, session: AsyncSession, user_id: int, date: datetime
    ) -> List[Income]:
        """Get all incomes for a specific date."""
        start = date.replace(hour=0, minute=0, second=0, microsecond=0)
        end = start.replace(hour=23, minute=59, second=59, microsecond=999999)
        result = await session.execute(
            select(Income).where(
                Income.user_id == user_id,
                Income.created_at >= start,
                Income.created_at <= end
            ).order_by(desc(Income.created_at))
        )
        return list(result.scalars().all())

    async def get_months_with_incomes(
        self, session: AsyncSession, user_id: int
    ) -> List[str]:
        """Return distinct YYYY-MM strings for months that have incomes."""
        result = await session.execute(
            select(func.strftime('%Y-%m', Income.created_at).label('month'))
            .where(Income.user_id == user_id)
            .group_by('month')
            .order_by(desc('month'))
        )
        return [row[0] for row in result.all()]

    async def get_dates_with_incomes(
        self, session: AsyncSession, user_id: int, year: int, month: int
    ) -> List[str]:
        """Return distinct YYYY-MM-DD strings for dates that have incomes in a given month."""
        month_str = f'{year:04d}-{month:02d}'
        result = await session.execute(
            select(func.strftime('%Y-%m-%d', Income.created_at).label('date'))
            .where(
                Income.user_id == user_id,
                func.strftime('%Y-%m', Income.created_at) == month_str
            )
            .group_by('date')
            .order_by(desc('date'))
        )
        return [row[0] for row in result.all()]


income_manager = IncomeManager()

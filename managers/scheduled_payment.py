"""Scheduled payment manager - CRUD and scheduling operations."""

import logging
from datetime import datetime, timedelta
from typing import List, Optional

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import ScheduledPayment

logger = logging.getLogger(__name__)


class ScheduledPaymentManager:
    """Manager for scheduled/recurring payment operations."""

    async def add_payment(
        self, session: AsyncSession, user_id: int,
        amount: float, description: str,
        category: Optional[str] = None,
        next_date: Optional[datetime] = None,
        period: Optional[str] = None,
        payment_type: str = 'expense'
    ) -> ScheduledPayment:
        """Add a new scheduled payment."""
        if next_date is None:
            next_date = datetime.utcnow()
        payment = ScheduledPayment(
            user_id=user_id,
            amount=amount,
            description=description,
            category=category,
            next_payment_date=next_date,
            period=period,
            payment_type=payment_type,
            is_active=True
        )
        session.add(payment)
        await session.commit()
        await session.refresh(payment)
        return payment

    async def get_active_payments_for_user(
        self, session: AsyncSession, user_id: int
    ) -> List[ScheduledPayment]:
        """Get all active scheduled payments for a user."""
        result = await session.execute(
            select(ScheduledPayment).where(
                ScheduledPayment.user_id == user_id,
                ScheduledPayment.is_active == True
            ).order_by(ScheduledPayment.next_payment_date)
        )
        return list(result.scalars().all())

    async def get_user_payments(
        self, session: AsyncSession, user_id: int,
        active_only: bool = True
    ) -> List[ScheduledPayment]:
        """Get all scheduled payments for a user."""
        query = select(ScheduledPayment).where(ScheduledPayment.user_id == user_id)
        if active_only:
            query = query.where(ScheduledPayment.is_active == True)
        query = query.order_by(ScheduledPayment.next_payment_date)
        result = await session.execute(query)
        return list(result.scalars().all())

    async def get_payments_due_now(self, session: AsyncSession) -> List[ScheduledPayment]:
        """Get all active payments that are due now (next_payment_date <= now)."""
        now = datetime.utcnow()
        result = await session.execute(
            select(ScheduledPayment).where(
                and_(
                    ScheduledPayment.is_active == True,
                    ScheduledPayment.next_payment_date <= now
                )
            )
        )
        return list(result.scalars().all())

    async def mark_reminded(self, session: AsyncSession, payment_id: int) -> None:
        """Mark that a reminder has been sent for this payment today."""
        result = await session.execute(
            select(ScheduledPayment).where(ScheduledPayment.id == payment_id)
        )
        payment = result.scalar_one_or_none()
        if payment:
            payment.last_reminded_at = datetime.utcnow()
            await session.commit()

    async def advance_next_date(self, session: AsyncSession, payment_id: int) -> None:
        """Advance next_payment_date by the period for recurring payments."""
        result = await session.execute(
            select(ScheduledPayment).where(ScheduledPayment.id == payment_id)
        )
        payment = result.scalar_one_or_none()
        if payment and payment.period:
            current = payment.next_payment_date
            if payment.period == 'daily':
                payment.next_payment_date = current + timedelta(days=1)
            elif payment.period == 'weekly':
                payment.next_payment_date = current + timedelta(weeks=1)
            elif payment.period == 'monthly':
                payment.next_payment_date = current + timedelta(days=30)
            elif payment.period == 'yearly':
                payment.next_payment_date = current + timedelta(days=365)
            else:
                # One-time payment — deactivate
                payment.is_active = False
            await session.commit()
        elif payment and not payment.period:
            # One-time payment — deactivate after reminder
            payment.is_active = False
            await session.commit()

    async def deactivate_payment(self, session: AsyncSession, payment_id: int) -> bool:
        """Deactivate a scheduled payment."""
        result = await session.execute(
            select(ScheduledPayment).where(ScheduledPayment.id == payment_id)
        )
        payment = result.scalar_one_or_none()
        if payment:
            payment.is_active = False
            await session.commit()
            return True
        return False

    async def delete_payment(self, session: AsyncSession, payment_id: int) -> bool:
        """Delete a scheduled payment entirely."""
        result = await session.execute(
            select(ScheduledPayment).where(ScheduledPayment.id == payment_id)
        )
        payment = result.scalar_one_or_none()
        if payment:
            await session.delete(payment)
            await session.commit()
            return True
        return False


    async def get_payment_by_id(
        self, session: AsyncSession, payment_id: int, user_id: int
    ) -> Optional[ScheduledPayment]:
        """Get a single payment by ID, verifying user ownership."""
        result = await session.execute(
            select(ScheduledPayment).where(
                ScheduledPayment.id == payment_id,
                ScheduledPayment.user_id == user_id
            )
        )
        return result.scalar_one_or_none()

    async def update_payment(
        self, session: AsyncSession, payment_id: int, user_id: int,
        **fields
    ) -> Optional[ScheduledPayment]:
        """Update one or more fields of a scheduled payment.
        fields keys: amount (float), description (str), category (str),
                     next_payment_date (datetime), period (str), payment_type (str)
        """
        payment = await self.get_payment_by_id(session, payment_id, user_id)
        if not payment:
            return None
        for key, value in fields.items():
            if hasattr(payment, key):
                setattr(payment, key, value)
        await session.commit()
        await session.refresh(payment)
        return payment


scheduled_payment_manager = ScheduledPaymentManager()

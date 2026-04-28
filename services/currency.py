"""Currency management service."""

import logging
from typing import Dict

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import User

logger = logging.getLogger(__name__)

CURRENCIES: Dict[str, tuple] = {
    "RUB": ("₽", "Рубли"),
    "USD": ("$", "Доллары"),
    "KRW": ("₩", "Воны"),
}

DEFAULT_CURRENCY = "RUB"


class CurrencyManager:
    """Manage user currency settings."""

    async def get_currency_for_user(self, session: AsyncSession, telegram_id: int) -> str:
        """Get the currency code for a user, defaulting to RUB."""
        result = await session.execute(
            select(User.currency).where(User.telegram_id == telegram_id)
        )
        code = result.scalar_one_or_none()
        if code and code in CURRENCIES:
            return code
        return DEFAULT_CURRENCY

    async def get_currency_symbol_for_user(self, session: AsyncSession, telegram_id: int) -> str:
        """Get the currency symbol for a user, defaulting to ruble sign."""
        code = await self.get_currency_for_user(session, telegram_id)
        return CURRENCIES[code][0]

    async def set_currency_for_user(self, session: AsyncSession, telegram_id: int, code: str) -> None:
        """Set the currency for a user."""
        result = await session.execute(
            select(User).where(User.telegram_id == telegram_id)
        )
        user = result.scalar_one_or_none()
        if user:
            user.currency = code
            await session.commit()

    def get_available_currencies(self) -> Dict[str, tuple]:
        """Get all available currencies."""
        return CURRENCIES


currency_manager = CurrencyManager()

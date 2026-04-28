"""Timezone management service."""

import logging
from datetime import datetime, timezone
from typing import Dict, List, Optional
from zoneinfo import ZoneInfo, available_timezones

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import User

logger = logging.getLogger(__name__)


class TimezoneManager:
    """Manage user timezone settings."""

    # Popular timezones grouped by UTC offset
    TIMEZONE_GROUPS: Dict[str, List[str]] = {
        "UTC-12:00": ["Etc/GMT+12"],
        "UTC-11:00": ["Pacific/Midway", "Pacific/Niue", "Etc/GMT+11"],
        "UTC-10:00": ["Pacific/Honolulu", "Pacific/Tahiti", "Etc/GMT+10"],
        "UTC-09:00": ["America/Anchorage", "Pacific/Gambier", "Etc/GMT+9"],
        "UTC-08:00": ["America/Los_Angeles", "America/Tijuana", "America/Vancouver", "Etc/GMT+8"],
        "UTC-07:00": ["America/Denver", "America/Phoenix", "America/Mazatlan", "Etc/GMT+7"],
        "UTC-06:00": ["America/Chicago", "America/Mexico_City", "America/Winnipeg", "Etc/GMT+6"],
        "UTC-05:00": ["America/New_York", "America/Toronto", "America/Bogota", "America/Lima", "Etc/GMT+5"],
        "UTC-04:00": ["America/Halifax", "America/Caracas", "America/Santiago", "Atlantic/Bermuda"],
        "UTC-03:00": ["America/Sao_Paulo", "America/Buenos_Aires", "America/Montevideo", "Atlantic/South_Georgia"],
        "UTC-02:00": ["Atlantic/South_Georgia", "Etc/GMT+2"],
        "UTC-01:00": ["Atlantic/Azores", "Atlantic/Cape_Verde", "Etc/GMT+1"],
        "UTC+00:00": ["Europe/London", "Europe/Lisbon", "Africa/Casablanca", "UTC"],
        "UTC+01:00": ["Europe/Berlin", "Europe/Paris", "Europe/Warsaw", "Europe/Stockholm", "Europe/Rome", "Europe/Madrid", "Africa/Lagos"],
        "UTC+02:00": ["Europe/Kiev", "Europe/Bucharest", "Europe/Athens", "Europe/Helsinki", "Africa/Cairo", "Africa/Johannesburg"],
        "UTC+03:00": ["Europe/Moscow", "Europe/Istanbul", "Europe/Minsk", "Asia/Riyadh", "Africa/Nairobi"],
        "UTC+04:00": ["Asia/Dubai", "Asia/Baku", "Asia/Tbilisi", "Europe/Samara"],
        "UTC+05:00": ["Asia/Karachi", "Asia/Tashkent", "Asia/Oral", "Asia/Aqtau"],
        "UTC+05:30": ["Asia/Kolkata", "Asia/Colombo"],
        "UTC+06:00": ["Asia/Almaty", "Asia/Dhaka", "Asia/Omsk", "Asia/Tashkent"],
        "UTC+07:00": ["Asia/Bangkok", "Asia/Ho_Chi_Minh", "Asia/Jakarta", "Asia/Krasnoyarsk"],
        "UTC+08:00": ["Asia/Shanghai", "Asia/Hong_Kong", "Asia/Singapore", "Asia/Taipei", "Asia/Irkutsk"],
        "UTC+09:00": ["Asia/Tokyo", "Asia/Seoul", "Asia/Yakutsk", "Asia/Chita"],
        "UTC+10:00": ["Australia/Sydney", "Australia/Melbourne", "Asia/Vladivostok", "Pacific/Port_Moresby"],
        "UTC+11:00": ["Asia/Magadan", "Pacific/Noumea", "Asia/Sakhalin"],
        "UTC+12:00": ["Pacific/Auckland", "Asia/Kamchatka", "Pacific/Fiji"],
    }

    async def get_timezone_for_user(self, session: AsyncSession, telegram_id: int) -> ZoneInfo:
        """Get the timezone for a user, defaulting to UTC."""
        result = await session.execute(
            select(User.timezone).where(User.telegram_id == telegram_id)
        )
        tz_name = result.scalar_one_or_none()
        if tz_name:
            try:
                return ZoneInfo(tz_name)
            except Exception:
                pass
        return ZoneInfo("UTC")

    async def set_timezone_for_user(self, session: AsyncSession, telegram_id: int, tz_name: str) -> None:
        """Set the timezone for a user."""
        result = await session.execute(
            select(User).where(User.telegram_id == telegram_id)
        )
        user = result.scalar_one_or_none()
        if user:
            user.timezone = tz_name
            await session.commit()

    async def get_now_for_user(self, session: AsyncSession, telegram_id: int) -> datetime:
        """Get current time in user's timezone."""
        tz = await self.get_timezone_for_user(session, telegram_id)
        return datetime.now(tz)

    def get_available_timezones(self) -> Dict[str, List[str]]:
        """Get timezones grouped by UTC offset."""
        return self.TIMEZONE_GROUPS


timezone_manager = TimezoneManager()

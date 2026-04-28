"""Authentication middleware for the bot."""

import logging

from aiogram import types
from aiogram.types import Message

from config import settings

logger = logging.getLogger(__name__)


async def auth_middleware(handler, event, data):
    """Middleware to check if user is authorized."""
    user_id = None

    if isinstance(event, Message):
        user_id = event.from_user.id
    elif hasattr(event, 'callback_query'):
        if event.callback_query and event.callback_query.from_user:
            user_id = event.callback_query.from_user.id
    elif hasattr(event, 'from_user'):
        user_id = event.from_user.id

    if user_id and settings.allowed_user_ids and user_id not in settings.allowed_user_ids:
        logger.warning(f"Unauthorized access attempt from user_id: {user_id}")
        return

    return await handler(event, data)

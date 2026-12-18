from aiogram import BaseMiddleware
from aiogram.types import Message

from ..database import AsyncSessionLocal
from ..services import ensure_user


class DbSessionMiddleware(BaseMiddleware):
    """Передаёт обработчику сессию БД (db) и текущего студента (actor)."""

    async def __call__(self, handler, event, data):
        user = event.from_user
        if user is None or user.is_bot:
            return None
        if isinstance(event, Message) and event.chat.type != "private":
            return None  # список личный, в группах бот не отвечает
        async with AsyncSessionLocal() as db:
            data["db"] = db
            data["actor"] = await ensure_user(db, user.id, user.first_name, user.username)
            return await handler(event, data)

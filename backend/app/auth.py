"""Проверка, что запрос к API пришёл из Telegram от этого пользователя.

Telegram подписывает initData токеном бота. Доверять user_id из адреса
запроса нельзя: его может подставить кто угодно.
"""
from datetime import datetime, timedelta, timezone

from aiogram.utils.web_app import safe_parse_webapp_init_data
from fastapi import Depends, Header, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from . import config, services
from .database import get_db

MAX_AGE = timedelta(hours=24)


async def current_user(
    x_telegram_init_data: str = Header(default=""),
    db: AsyncSession = Depends(get_db),
) -> services.Actor:
    try:
        data = safe_parse_webapp_init_data(config.BOT_TOKEN, x_telegram_init_data)
    except (ValueError, TypeError, KeyError):
        raise HTTPException(401, "Откройте приложение через бота в Telegram.") from None
    if data.user is None or datetime.now(timezone.utc) - data.auth_date > MAX_AGE:
        raise HTTPException(401, "Сессия устарела. Закройте приложение и откройте его снова.")
    return await services.ensure_user(
        db, data.user.id, data.user.first_name, data.user.username)

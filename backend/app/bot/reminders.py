"""SC-03. Напоминания о приближающихся сроках."""
import asyncio
import logging
from datetime import datetime, timedelta
from html import escape
from typing import Optional

from aiogram import Bot
from sqlalchemy import or_, select

from ..config import local_now, utcnow
from ..database import AsyncSessionLocal
from ..models import Reminder, Task, TaskStatus, User, UserSubject
from ..services import DONE
from .keyboards import TaskCb, btn, inline

log = logging.getLogger(__name__)
HOURS = range(9, 22)  # ночью не беспокоим
FRESH = timedelta(hours=1)  # о только что созданной задаче напоминать рано


async def run_reminder_check(bot: Bot, now: Optional[datetime] = None) -> tuple[int, int]:
    """Возвращает число отправленных и недоставленных напоминаний."""
    now = now or local_now()
    if now.hour not in HOURS:
        return 0, 0
    sent = failed = 0
    async with AsyncSessionLocal() as db:
        rows = (await db.execute(
            select(Task.task_id, Task.title, Task.due_date, User.telegram_id)
            .join(UserSubject, Task.user_subject_id == UserSubject.user_subject_id)
            .join(User, UserSubject.user_id == User.user_id)
            .join(TaskStatus, Task.status_id == TaskStatus.status_id)
            .outerjoin(Reminder, Reminder.task_id == Task.task_id)
            .where(
                TaskStatus.status_code != DONE,
                Task.due_date.between(now.date(), now.date() + timedelta(days=1)),
                Task.created_at <= utcnow() - FRESH,
                or_(Reminder.status.is_(None), Reminder.status != "sent"))
            .order_by(Task.due_date)
        )).all()
        for task_id, title, due_date, telegram_id in rows:
            day = "Сегодня" if due_date == now.date() else "Завтра"
            try:
                await bot.send_message(
                    telegram_id, f"⏰ {day} срок: <b>{escape(title)}</b>",
                    reply_markup=inline([
                        btn("Открыть", TaskCb(action="open", id=task_id)),
                        btn("✅ Выполнено", TaskCb(action="done", id=task_id))]))
                status, sent = "sent", sent + 1
            except Exception as error:  # сбой одной отправки не прерывает остальные
                log.warning("Напоминание по задаче %s не доставлено: %s", task_id, error)
                status, failed = "failed", failed + 1
            try:
                reminder = await db.scalar(select(Reminder).where(Reminder.task_id == task_id))
                if reminder is None:
                    reminder = Reminder(task_id=task_id)
                    db.add(reminder)
                reminder.status = status
                await db.commit()
            except Exception:  # например, задачу удалили во время рассылки
                await db.rollback()
                log.exception("Не удалось сохранить статус напоминания %s", task_id)
            await asyncio.sleep(0.05)
    if rows:
        log.info("Напоминания: отправлено %s, не доставлено %s", sent, failed)
    return sent, failed

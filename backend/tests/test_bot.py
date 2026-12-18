"""Диалоги бота: настоящий диспетчер, вместо Telegram — запись исходящих запросов."""
from datetime import datetime, timedelta, timezone
from itertools import count

import pytest
from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.base import BaseSession
from aiogram.exceptions import TelegramForbiddenError
from aiogram.methods import AnswerCallbackQuery, EditMessageText, SendMessage
from aiogram.types import CallbackQuery, Chat, Message, Update
from aiogram.types import User as TgUser
from sqlalchemy import func, select, update

from app import config, services
from app.bot import keyboards as kb
from app.bot.reminders import run_reminder_check
from app.bot.setup import create_dispatcher
from app.config import local_now, today, utcnow
from app.models import Feedback, Reminder, Task, User

ids = count(1)


class FakeSession(BaseSession):
    def __init__(self):
        super().__init__()
        self.sent = []
        self.blocked = False

    async def make_request(self, bot, method, timeout=None):
        if self.blocked:
            raise TelegramForbiddenError(method, "bot was blocked by the user")
        self.sent.append(method)
        if isinstance(method, SendMessage):
            return Message(message_id=next(ids), date=datetime.now(timezone.utc),
                           chat=Chat(id=1, type="private"), text=method.text)
        return True

    async def close(self): ...

    async def stream_content(self, *args, **kwargs):
        yield b""


class Student:
    def __init__(self, dp, bot, user_id):
        self.dp, self.bot, self.tg = dp, bot, TgUser(id=user_id, is_bot=False, first_name="<Аня>")
        self.chat = Chat(id=user_id, type="private")

    def _message(self, text=None):
        return Message(message_id=next(ids), date=datetime.now(timezone.utc), chat=self.chat,
                       from_user=self.tg, text=text)

    async def say(self, text):
        await self.dp.feed_update(self.bot, Update(update_id=next(ids), message=self._message(text)))

    async def click(self, data):
        data = data if isinstance(data, str) else data.pack()
        await self.dp.feed_update(self.bot, Update(update_id=next(ids), callback_query=CallbackQuery(
            id="1", from_user=self.tg, chat_instance="1", message=self._message("x"), data=data)))

    @property
    def screen(self):
        return next(m for m in reversed(self.bot.session.sent)
                    if isinstance(m, (SendMessage, EditMessageText)))

    @property
    def alert(self):
        last = self.bot.session.sent[-1]
        return last.text if isinstance(last, AnswerCallbackQuery) else None

    def button(self, label):
        for row in self.screen.reply_markup.inline_keyboard:
            for button in row:
                if label in button.text:
                    return button.callback_data
        raise AssertionError(f"нет кнопки {label!r}")


@pytest.fixture
def bot():
    return Bot(config.BOT_TOKEN, session=FakeSession(),
               default=DefaultBotProperties(parse_mode="HTML"))


@pytest.fixture
def student(bot):
    dp = create_dispatcher()
    return lambda user_id=1: Student(dp, bot, user_id)


async def make_task(s: Student, title="Лаба", due="Завтра"):
    await s.say(kb.BTN_NEW_SUBJECT)
    await s.say("Физика")
    await s.say(kb.BTN_NEW_TASK)
    await s.click(s.button("Физика"))
    await s.say(title)
    await s.click("skip")
    await s.click(s.button(due))


async def test_first_start_asks_channel(student, db):
    s = student()
    await s.say("/start")
    assert "Откуда" in s.screen.text
    await s.click(s.button("Студенческие"))
    user = await db.scalar(select(User))
    assert user.channel_id == 2
    await s.say("/start")
    assert "Откуда" not in s.screen.text


async def test_start_link_sets_channel(student, db):
    s = student()
    await s.say("/start referral")
    assert "Откуда" not in s.screen.text
    assert (await db.scalar(select(User))).channel_id == 3


async def test_create_task_with_input_errors(student, db):
    s = student()
    await s.say(kb.BTN_NEW_TASK)
    assert "Сначала добавьте предмет" in s.screen.text
    await s.click(s.button("Добавить предмет"))
    await s.say("x" * 65)
    assert "не больше 64" in s.screen.text
    await s.say("Физика & <b>")  # повторный ввод без перезапуска диалога
    await s.say(kb.BTN_NEW_TASK)
    await s.click(s.button("Физика"))
    await s.say("Решить <5> задач")
    await s.say("Глава 1")
    for wrong in ("завтра", "31.02.2030", "01.01.2020"):
        await s.say(wrong)
        assert "⚠️" in s.screen.text
    due = today() + timedelta(days=3)
    await s.say(f"{due:%d.%m.%Y}")
    assert "Задача сохранена" in s.screen.text
    assert "&lt;5&gt;" in s.screen.text
    task = await db.scalar(select(Task))
    assert (task.title, task.description, task.due_date) == ("Решить <5> задач", "Глава 1", due)


async def test_complete_edit_delete(student, db):
    s = student()
    await make_task(s)
    task_id = await db.scalar(select(Task.task_id))
    await s.click(s.button("Изменить"))
    await s.click(s.button("Название"))
    await s.say("Новое имя")
    assert "Новое имя" in s.screen.text
    await s.click(kb.TaskCb(action="due", id=task_id))
    await s.click(s.button("Без срока"))
    assert "без срока" in s.screen.text
    await s.say(kb.BTN_TASKS)
    await s.click(s.button("Выполнено"))
    assert "Здесь пусто" in s.screen.text
    await s.click(s.button("Выполненные"))
    await s.click(s.button("Новое имя"))
    await s.click(s.button("Вернуть"))
    await s.click(s.button("Удалить"))
    await s.click(s.button("Да"))
    assert await db.scalar(select(func.count()).select_from(Task)) == 0


async def test_foreign_task_is_not_found(student, db):
    await make_task(student(1))
    task_id = await db.scalar(select(Task.task_id))
    stranger = student(2)
    for action in ("open", "done", "delok", "title"):
        await stranger.click(kb.TaskCb(action=action, id=task_id))
        assert "Задача не найдена" in stranger.alert
    assert (await db.scalar(select(Task))).status_id == 1


async def test_subject_rename_and_delete(student, db):
    s = student()
    await make_task(s)
    await s.say(kb.BTN_SUBJECTS)
    await s.click(s.button("Физика"))
    await s.click(s.button("Переименовать"))
    await s.say("Оптика")
    await s.click(s.button("Удалить"))
    assert "Оптика" in s.screen.text and ": 1." in s.screen.text
    await s.click(s.button("Да"))
    assert await db.scalar(select(func.count()).select_from(Task)) == 0


async def test_menu_interrupts_dialog_and_cancel(student):
    s = student()
    await s.say(kb.BTN_NEW_SUBJECT)
    await s.say(kb.BTN_TASKS)
    assert "Актуальные" in s.screen.text
    await s.say("просто текст")
    assert "меню" in s.screen.text
    await s.say(kb.BTN_NEW_SUBJECT)
    await s.click("cancel")
    assert "отменён" in s.screen.text
    await s.click("skip")
    assert "устарела" in s.alert


async def test_long_list_fits_telegram_limits(student, db):
    s = student()
    await make_task(s, "я" * 200)
    uid = await db.scalar(select(User.user_id))
    sid = (await services.list_subjects(db, uid))[0].user_subject_id
    for _ in range(20):
        await services.create_task(db, uid, sid, "&" * 200, "&" * 1000)
    await s.say(kb.BTN_TASKS)
    assert "1 из 3" in str(s.screen.reply_markup)
    await s.click(s.button("›"))
    assert "2 из 3" in str(s.screen.reply_markup)


async def test_feedback(student, db):
    s = student()
    await s.say(kb.BTN_FEEDBACK)
    await s.click(s.button("4"))
    await s.say("Удобно")
    row = await db.scalar(select(Feedback))
    assert (row.rating, row.comment_text) == (4, "Удобно")


async def test_database_failure_is_reported(student, monkeypatch):
    async def broken(*args, **kwargs):
        raise RuntimeError("db is down")
    s = student()
    monkeypatch.setattr(services, "list_tasks", broken)
    await s.say(kb.BTN_TASKS)
    assert "Повторите позже" in s.screen.text


async def test_reminder_is_sent_once_and_retried(student, bot, db):
    await make_task(student(5))
    day = local_now().replace(hour=12)
    assert await run_reminder_check(bot, day) == (0, 0)  # задача только что создана
    await db.execute(update(Task).values(created_at=utcnow() - timedelta(hours=2)))
    await db.commit()
    assert await run_reminder_check(bot, day.replace(hour=3)) == (0, 0)  # ночь

    bot.session.blocked = True
    assert await run_reminder_check(bot, day) == (0, 1)
    assert await db.scalar(select(Reminder.status)) == "failed"
    await db.rollback()
    bot.session.blocked = False
    assert await run_reminder_check(bot, day) == (1, 0)
    assert bot.session.sent[-1].chat_id == 5
    assert await run_reminder_check(bot, day) == (0, 0)

    # перенос срока снова включает напоминание
    uid = await db.scalar(select(User.user_id))
    tid = await db.scalar(select(Task.task_id))
    await services.update_task(db, uid, tid, {"due_date": today()})
    assert await run_reminder_check(bot, day) == (1, 0)


def test_callback_data_fits_64_bytes():
    big = 4294967295
    for cb in (kb.TaskCb(action="in_progress", id=big), kb.SubjectCb(action="rename", id=big),
               kb.ListCb(scope="active", subject=big, page=99999)):
        assert len(cb.pack().encode()) <= 64

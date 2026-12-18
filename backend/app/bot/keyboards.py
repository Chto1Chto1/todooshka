from aiogram.filters.callback_data import CallbackData
from aiogram.types import (
    InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup, WebAppInfo,
)

from .. import config
from ..database import CHANNELS

BTN_TASKS = "📋 Мои задачи"
BTN_NEW_TASK = "➕ Новая задача"
BTN_SUBJECTS = "📚 Предметы"
BTN_NEW_SUBJECT = "➕ Добавить предмет"
BTN_FEEDBACK = "💬 Отзыв"
BTN_HELP = "❓ Помощь"

STATUS_ICON = {"new": "🆕", "in_progress": "🔧", "done": "✅"}


# callback_data ограничены 64 байтами, поэтому префиксы короткие
class SubjectCb(CallbackData, prefix="s"):
    action: str  # open, rename, del, delok, pick
    id: int


class TaskCb(CallbackData, prefix="t"):
    action: str  # open, edit, title, desc, due, del, delok, new, in_progress, done
    id: int


class ListCb(CallbackData, prefix="l"):
    scope: str  # active, done
    subject: int = 0
    page: int = 0


class DueCb(CallbackData, prefix="d"):
    value: str  # today, tomorrow, week, none


class ChannelCb(CallbackData, prefix="c"):
    code: str


class RateCb(CallbackData, prefix="r"):
    rating: int


def short(text: str, limit: int = 40) -> str:
    return text if len(text) <= limit else text[:limit - 1] + "…"


def btn(text: str, callback) -> InlineKeyboardButton:
    data = callback if isinstance(callback, str) else callback.pack()
    return InlineKeyboardButton(text=text, callback_data=data)


def inline(*rows) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[list(row) for row in rows if row])


def main_menu() -> ReplyKeyboardMarkup:
    rows = [[BTN_TASKS, BTN_NEW_TASK], [BTN_SUBJECTS, BTN_NEW_SUBJECT], [BTN_FEEDBACK, BTN_HELP]]
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=text) for text in row] for row in rows],
        resize_keyboard=True, is_persistent=True)


def mini_app():
    if not config.MINI_APP_URL:
        return None
    return inline([InlineKeyboardButton(
        text="Открыть планировщик", web_app=WebAppInfo(url=config.MINI_APP_URL))])


def channels() -> InlineKeyboardMarkup:
    return inline(*[[btn(name, ChannelCb(code=code))] for code, name in CHANNELS.values()])


def cancel() -> InlineKeyboardMarkup:
    return inline([btn("Отмена", "cancel")])


def skip() -> InlineKeyboardMarkup:
    return inline([btn("Пропустить", "skip"), btn("Отмена", "cancel")])


def due() -> InlineKeyboardMarkup:
    return inline(
        [btn("Сегодня", DueCb(value="today")), btn("Завтра", DueCb(value="tomorrow"))],
        [btn("Через неделю", DueCb(value="week")), btn("Без срока", DueCb(value="none"))],
        [btn("Отмена", "cancel")])


def ratings() -> InlineKeyboardMarkup:
    return inline([btn(f"{n} ⭐", RateCb(rating=n)) for n in range(1, 6)])

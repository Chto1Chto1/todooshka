"""Тексты и экраны бота."""
from datetime import timedelta
from html import escape

from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, Message

from .. import services
from ..config import today
from . import keyboards as kb
from .keyboards import ListCb, SubjectCb, TaskCb, btn, inline, short

PAGE_SIZE = 8


async def show(event: Message | CallbackQuery, text: str, markup=None) -> None:
    """Новое сообщение в ответ на текст, правка текущего в ответ на кнопку."""
    if isinstance(event, Message):
        await event.answer(text, reply_markup=markup)
        return
    if isinstance(event.message, Message):
        try:
            await event.message.edit_text(text, reply_markup=markup)
        except TelegramBadRequest as error:
            if "not modified" not in str(error):
                await event.message.answer(text, reply_markup=markup)
    else:  # сообщение слишком старое, править его нельзя
        await event.bot.send_message(event.from_user.id, text, reply_markup=markup)
    await event.answer()


def due_text(task) -> str:
    if task.due_date is None:
        return "без срока"
    text = f"{task.due_date:%d.%m.%Y}"
    if task.status.status_code == services.DONE:
        return text
    days = (task.due_date - today()).days
    if days < 0:
        return f"{text} — просрочено"
    return text + {0: " — сегодня", 1: " — завтра"}.get(days, "")


def due_shortcut(value: str):
    days = {"today": 0, "tomorrow": 1, "week": 7}.get(value)
    return None if days is None else services.check_due_date(today() + timedelta(days=days))


async def subjects_screen(event, db, user_id: int, note: str = "") -> None:
    rows = await services.list_subjects(db, user_id)
    if not rows:
        await show(event, note + "Предметов пока нет. Добавьте первый.",
                   inline([btn(kb.BTN_NEW_SUBJECT, "subject_add")]))
        return
    counts = await services.active_counts(db, user_id)
    # Telegram допускает не больше 100 кнопок в сообщении
    buttons = [[btn(f"{short(r.name)} ({counts.get(r.user_subject_id, 0)})",
                    SubjectCb(action="open", id=r.user_subject_id))] for r in rows[:90]]
    await show(event, note + "<b>Ваши предметы</b>\nВ скобках число невыполненных задач.",
               inline(*buttons, [btn(kb.BTN_NEW_SUBJECT, "subject_add")]))


async def subject_screen(event, db, user_id: int, subject_id: int, note: str = "") -> None:
    row = await services.get_subject(db, user_id, subject_id)
    count = (await services.active_counts(db, user_id)).get(subject_id, 0)
    await show(event, f"{note}📚 <b>{escape(row.name)}</b>\nНевыполненных задач: {count}", inline(
        [btn("📋 Задачи", ListCb(scope="active", subject=subject_id)),
         btn(kb.BTN_NEW_TASK, SubjectCb(action="pick", id=subject_id))],
        [btn("✏️ Переименовать", SubjectCb(action="rename", id=subject_id)),
         btn("🗑 Удалить", SubjectCb(action="del", id=subject_id))],
        [btn("‹ К предметам", "subjects")]))


async def tasks_screen(event, db, user_id: int, where: ListCb = ListCb(scope="active"),
                       note: str = "") -> None:
    title = "Актуальные задачи" if where.scope == "active" else "Выполненные задачи"
    if where.subject:
        subject = await services.get_subject(db, user_id, where.subject)
        title += f": {escape(subject.name)}"
    tasks = await services.list_tasks(db, user_id, where.scope, where.subject)
    pages = max(1, -(-len(tasks) // PAGE_SIZE))
    page = min(where.page, pages - 1)
    shown = tasks[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]

    lines, buttons = [f"{note}<b>{title}</b>"], []
    for number, task in enumerate(shown, page * PAGE_SIZE + 1):
        icon = kb.STATUS_ICON[task.status.status_code]
        lines.append(f"{number}. {icon} <b>{escape(short(task.title, 100))}</b>\n"
                     f"{escape(task.user_subject.name)}, {due_text(task)}")
        row = [btn(f"{number}. {short(task.title, 28)}", TaskCb(action="open", id=task.task_id))]
        if where.scope == "active":
            row.append(btn("✅ Выполнено", TaskCb(action="done", id=task.task_id)))
        buttons.append(row)
    if not tasks:
        lines.append("Здесь пусто.")
    if pages > 1:
        buttons.append([
            btn("‹", where.model_copy(update={"page": (page - 1) % pages})),
            btn(f"{page + 1} из {pages}", where.model_copy(update={"page": page})),
            btn("›", where.model_copy(update={"page": (page + 1) % pages}))])
    other = ("done", "Выполненные") if where.scope == "active" else ("active", "Актуальные")
    buttons.append([btn(other[1], ListCb(scope=other[0], subject=where.subject)),
                    btn("📚 По предметам", "subjects")])
    await show(event, "\n\n".join(lines), inline(*buttons))


async def task_screen(event, db, user_id: int, task_id: int, note: str = "") -> None:
    task = await services.get_task(db, user_id, task_id)
    code = task.status.status_code
    text = (f"{note}<b>{escape(task.title)}</b>\n\n"
            f"Предмет: {escape(task.user_subject.name)}\n"
            f"Срок: {due_text(task)}\n"
            f"Статус: {kb.STATUS_ICON[code]} {escape(task.status.status_name)}")
    if task.description:
        text += f"\n\n{escape(task.description)}"
    status = []
    if code == "new":
        status.append(btn("🔧 В работу", TaskCb(action="in_progress", id=task_id)))
    if code == services.DONE:
        status.append(btn("↩️ Вернуть в работу", TaskCb(action="in_progress", id=task_id)))
    else:
        status.append(btn("✅ Выполнено", TaskCb(action="done", id=task_id)))
    await show(event, text, inline(
        status,
        [btn("✏️ Изменить", TaskCb(action="edit", id=task_id)),
         btn("🗑 Удалить", TaskCb(action="del", id=task_id))],
        [btn("‹ К задачам", ListCb(scope="active"))]))

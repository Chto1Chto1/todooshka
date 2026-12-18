from html import escape

from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from ... import services
from .. import keyboards as kb
from ..keyboards import DueCb, ListCb, SubjectCb, TaskCb, btn, inline, short
from ..states import EditTask, NewTask
from ..views import due_shortcut, show, task_screen, tasks_screen

ASK_DUE = "Срок выполнения? Выберите кнопку или введите дату в формате ДД.ММ.ГГГГ."


# --- создание задачи (SC-01) -------------------------------------------------

async def start_new_task(message: Message, state: FSMContext, db, actor):
    await state.clear()
    rows = await services.list_subjects(db, actor.user_id)
    if not rows:
        await message.answer("Сначала добавьте предмет: каждая задача относится к предмету.",
                             reply_markup=inline([btn(kb.BTN_NEW_SUBJECT, "subject_add")]))
        return
    await message.answer("По какому предмету задача?", reply_markup=inline(
        *[[btn(short(r.name), SubjectCb(action="pick", id=r.user_subject_id))] for r in rows[:90]],
        [btn("Отмена", "cancel")]))


async def pick_subject(query: CallbackQuery, callback_data: SubjectCb, state: FSMContext,
                       db, actor):
    row = await services.get_subject(db, actor.user_id, callback_data.id)
    await state.set_state(NewTask.title)
    await state.set_data({"subject_id": callback_data.id})
    await show(query, f"Предмет: <b>{escape(row.name)}</b>\n\nВведите название задачи.",
               kb.cancel())


async def new_title(message: Message, state: FSMContext):
    title = services.clean_text(message.text, services.TITLE_MAX, "Название задачи")
    await state.update_data(title=title)
    await state.set_state(NewTask.description)
    await message.answer("Добавьте описание или пропустите этот шаг.", reply_markup=kb.skip())


async def new_description(message: Message, state: FSMContext):
    text = services.clean_optional(message.text, services.DESCRIPTION_MAX, "Описание")
    await state.update_data(description=text)
    await state.set_state(NewTask.due)
    await message.answer(ASK_DUE, reply_markup=kb.due())


async def skip_description(query: CallbackQuery, state: FSMContext):
    await state.set_state(NewTask.due)
    await show(query, ASK_DUE, kb.due())


async def finish_new_task(event, state: FSMContext, db, actor, due_date):
    data = await state.get_data()
    task = await services.create_task(db, actor.user_id, data["subject_id"], data["title"],
                                      data.get("description"), due_date)
    await state.clear()
    await task_screen(event, db, actor.user_id, task.task_id, "Задача сохранена.\n\n")


async def new_due_text(message: Message, state: FSMContext, db, actor):
    await finish_new_task(message, state, db, actor, services.parse_due_date(message.text))


async def new_due_button(query: CallbackQuery, callback_data: DueCb, state: FSMContext, db, actor):
    await finish_new_task(query, state, db, actor, due_shortcut(callback_data.value))


# --- просмотр, статус, удаление ------------------------------------------------

async def list_(query: CallbackQuery, callback_data: ListCb, db, actor):
    await tasks_screen(query, db, actor.user_id, callback_data)


async def open_(query: CallbackQuery, callback_data: TaskCb, db, actor):
    await task_screen(query, db, actor.user_id, callback_data.id)


async def set_status(query: CallbackQuery, callback_data: TaskCb, db, actor):
    """SC-02. Изменение статуса с проверкой владельца."""
    task = await services.update_task(db, actor.user_id, callback_data.id,
                                      {"status": callback_data.action})
    if callback_data.action == services.DONE:
        await tasks_screen(query, db, actor.user_id,
                           note=f"Выполнено: {escape(short(task.title, 100))}\n\n")
    else:
        await task_screen(query, db, actor.user_id, callback_data.id)


async def ask_delete(query: CallbackQuery, callback_data: TaskCb, db, actor):
    task = await services.get_task(db, actor.user_id, callback_data.id)
    await show(query, f"Удалить задачу «{escape(task.title)}»?", inline(
        [btn("Да, удалить", TaskCb(action="delok", id=callback_data.id)),
         btn("Нет", TaskCb(action="open", id=callback_data.id))]))


async def delete(query: CallbackQuery, callback_data: TaskCb, db, actor):
    await services.delete_task(db, actor.user_id, callback_data.id)
    await tasks_screen(query, db, actor.user_id, note="Задача удалена.\n\n")


# --- редактирование (ФТ-14) ------------------------------------------------------

async def edit_menu(query: CallbackQuery, callback_data: TaskCb, db, actor):
    task = await services.get_task(db, actor.user_id, callback_data.id)
    await show(query, f"Что изменить в задаче «{escape(task.title)}»?", inline(
        [btn("Название", TaskCb(action="title", id=callback_data.id)),
         btn("Описание", TaskCb(action="desc", id=callback_data.id)),
         btn("Срок", TaskCb(action="due", id=callback_data.id))],
        [btn("‹ Назад", TaskCb(action="open", id=callback_data.id))]))


async def ask_edit(query: CallbackQuery, callback_data: TaskCb, state: FSMContext, db, actor):
    await services.get_task(db, actor.user_id, callback_data.id)
    new_state, text, markup = {
        "title": (EditTask.title, "Введите новое название задачи.", kb.cancel()),
        "desc": (EditTask.description, "Введите новое описание. «Пропустить» сделает его пустым.",
                 kb.skip()),
        "due": (EditTask.due, ASK_DUE, kb.due()),
    }[callback_data.action]
    await state.set_state(new_state)
    await state.set_data({"task_id": callback_data.id})
    await show(query, text, markup)


async def save_edit(event, state: FSMContext, db, actor, changes: dict):
    task_id = (await state.get_data())["task_id"]
    await services.update_task(db, actor.user_id, task_id, changes)
    await state.clear()
    await task_screen(event, db, actor.user_id, task_id, "Изменения сохранены.\n\n")


async def edit_title(message: Message, state: FSMContext, db, actor):
    await save_edit(message, state, db, actor, {"title": message.text})


async def edit_description(message: Message, state: FSMContext, db, actor):
    await save_edit(message, state, db, actor, {"description": message.text})


async def clear_description(query: CallbackQuery, state: FSMContext, db, actor):
    await save_edit(query, state, db, actor, {"description": None})


async def edit_due_text(message: Message, state: FSMContext, db, actor):
    await save_edit(message, state, db, actor, {"due_date": services.parse_due_date(message.text)})


async def edit_due_button(query: CallbackQuery, callback_data: DueCb, state: FSMContext, db, actor):
    await save_edit(query, state, db, actor, {"due_date": due_shortcut(callback_data.value)})


def create_router() -> Router:
    router = Router()
    message, callback = router.message.register, router.callback_query.register
    callback(pick_subject, SubjectCb.filter(F.action == "pick"))
    message(new_title, NewTask.title, F.text)
    message(new_description, NewTask.description, F.text)
    callback(skip_description, StateFilter(NewTask.description), F.data == "skip")
    message(new_due_text, NewTask.due, F.text)
    callback(new_due_button, StateFilter(NewTask.due), DueCb.filter())

    callback(list_, ListCb.filter())
    callback(open_, TaskCb.filter(F.action == "open"))
    callback(set_status, TaskCb.filter(F.action.in_({"new", "in_progress", "done"})))
    callback(ask_delete, TaskCb.filter(F.action == "del"))
    callback(delete, TaskCb.filter(F.action == "delok"))

    callback(edit_menu, TaskCb.filter(F.action == "edit"))
    callback(ask_edit, TaskCb.filter(F.action.in_({"title", "desc", "due"})))
    message(edit_title, EditTask.title, F.text)
    message(edit_description, EditTask.description, F.text)
    callback(clear_description, StateFilter(EditTask.description), F.data == "skip")
    message(edit_due_text, EditTask.due, F.text)
    callback(edit_due_button, StateFilter(EditTask.due), DueCb.filter())
    return router

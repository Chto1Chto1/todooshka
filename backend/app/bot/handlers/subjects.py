from html import escape

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from ... import services
from .. import keyboards as kb
from ..keyboards import SubjectCb, btn, inline
from ..states import SubjectForm
from ..views import show, subject_screen, subjects_screen


async def list_(query: CallbackQuery, db, actor):
    await subjects_screen(query, db, actor.user_id)


async def open_(query: CallbackQuery, callback_data: SubjectCb, db, actor):
    await subject_screen(query, db, actor.user_id, callback_data.id)


async def ask_rename(query: CallbackQuery, callback_data: SubjectCb, state: FSMContext, db, actor):
    row = await services.get_subject(db, actor.user_id, callback_data.id)
    await state.set_state(SubjectForm.name)
    await state.set_data({"subject_id": callback_data.id})
    await show(query, f"Новое название для «{escape(row.name)}»:", kb.cancel())


async def save_name(message: Message, state: FSMContext, db, actor):
    subject_id = (await state.get_data()).get("subject_id")
    row = await services.save_subject(db, actor.user_id, message.text, subject_id)
    await state.clear()
    if subject_id:
        await subject_screen(message, db, actor.user_id, subject_id, "Переименовал.\n\n")
    else:
        await subjects_screen(message, db, actor.user_id,
                              f"Добавил предмет «{escape(row.name)}».\n\n")


async def ask_delete(query: CallbackQuery, callback_data: SubjectCb, db, actor):
    row = await services.get_subject(db, actor.user_id, callback_data.id)
    total = len(await services.list_tasks(db, actor.user_id, "all", callback_data.id))
    await show(query, f"Удалить «{escape(row.name)}»? Вместе с предметом удалятся "
                      f"все его задачи, включая выполненные: {total}.", inline(
        [btn("Да, удалить", SubjectCb(action="delok", id=callback_data.id)),
         btn("Нет", SubjectCb(action="open", id=callback_data.id))]))


async def delete(query: CallbackQuery, callback_data: SubjectCb, db, actor):
    await services.delete_subject(db, actor.user_id, callback_data.id)
    await subjects_screen(query, db, actor.user_id, "Предмет удалён.\n\n")


def create_router() -> Router:
    router = Router()
    router.message.register(save_name, SubjectForm.name, F.text)
    router.callback_query.register(list_, F.data == "subjects")
    router.callback_query.register(open_, SubjectCb.filter(F.action == "open"))
    router.callback_query.register(ask_rename, SubjectCb.filter(F.action == "rename"))
    router.callback_query.register(ask_delete, SubjectCb.filter(F.action == "del"))
    router.callback_query.register(delete, SubjectCb.filter(F.action == "delok"))
    return router

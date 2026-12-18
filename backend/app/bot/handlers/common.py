from html import escape

from aiogram import F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from ... import services
from .. import keyboards as kb
from ..states import SubjectForm
from ..views import show, subjects_screen, tasks_screen
from .tasks import start_new_task

HELP = (
    "<b>Как пользоваться</b>\n\n"
    "1. Добавьте предмет, например «Базы данных».\n"
    "2. Создайте задачу: предмет, название, описание и срок. Описание и срок можно пропустить.\n"
    "3. В «Моих задачах» отмечайте выполненные.\n\n"
    "Если у задачи есть срок, я напомню о ней накануне. "
    "Остановить ввод можно командой /cancel."
)


async def start(message: Message, command: CommandObject, state: FSMContext, db, actor):
    await state.clear()
    await services.log_start(db, actor.user_id)
    await message.answer(
        f"Привет, {escape(actor.first_name)}! Я ToDooshka, помогу не терять учебные задачи.\n\n"
        "Начните с добавления предмета, затем создайте для него задачу.",
        reply_markup=kb.main_menu())
    if kb.mini_app():
        await message.answer("То же самое есть в виде приложения:", reply_markup=kb.mini_app())
    # ссылка вида t.me/<бот>?start=community сразу записывает канал
    known = await services.set_channel(db, actor.user_id, command.args) if command.args else False
    if actor.is_new and not known:
        await message.answer("Откуда вы узнали о боте?", reply_markup=kb.channels())


async def save_channel(query: CallbackQuery, callback_data: kb.ChannelCb, db, actor):
    await services.set_channel(db, actor.user_id, callback_data.code)
    await show(query, "Спасибо, записал.")


async def help_(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(HELP, reply_markup=kb.main_menu())


async def cancel(event: Message | CallbackQuery, state: FSMContext):
    await state.clear()
    await show(event, "Ввод отменён.")


async def my_tasks(message: Message, state: FSMContext, db, actor):
    await state.clear()
    await tasks_screen(message, db, actor.user_id)


async def my_subjects(message: Message, state: FSMContext, db, actor):
    await state.clear()
    await subjects_screen(message, db, actor.user_id)


async def new_subject(event: Message | CallbackQuery, state: FSMContext):
    await state.clear()
    await state.set_state(SubjectForm.name)
    await show(event, "Введите название предмета, например «Базы данных».", kb.cancel())


async def feedback(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Как вам бот? Поставьте оценку.", reply_markup=kb.ratings())


async def unknown_message(message: Message, state: FSMContext):
    if await state.get_state():
        await message.answer("Здесь нужен текст или кнопка под сообщением. Отмена: /cancel")
    else:
        await message.answer("Выберите действие в меню.", reply_markup=kb.main_menu())


async def unknown_callback(query: CallbackQuery):
    await query.answer("Кнопка устарела. Откройте нужный раздел из меню.", show_alert=True)


def create_router() -> Router:
    router = Router()
    router.message.register(start, CommandStart())
    router.message.register(help_, Command("help"))
    router.message.register(help_, F.text == kb.BTN_HELP)
    router.message.register(cancel, Command("cancel"))
    router.message.register(my_tasks, F.text == kb.BTN_TASKS)
    router.message.register(start_new_task, F.text == kb.BTN_NEW_TASK)
    router.message.register(my_subjects, F.text == kb.BTN_SUBJECTS)
    router.message.register(new_subject, F.text == kb.BTN_NEW_SUBJECT)
    router.message.register(feedback, F.text == kb.BTN_FEEDBACK)
    router.callback_query.register(new_subject, F.data == "subject_add")
    router.callback_query.register(cancel, F.data == "cancel")
    router.callback_query.register(save_channel, kb.ChannelCb.filter())
    return router


def create_fallback_router() -> Router:
    router = Router()
    router.message.register(unknown_message)
    router.callback_query.register(unknown_callback)
    return router

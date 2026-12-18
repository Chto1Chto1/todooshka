from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from ... import services
from .. import keyboards as kb
from ..states import FeedbackForm
from ..views import show


async def rate(query: CallbackQuery, callback_data: kb.RateCb, state: FSMContext):
    await state.set_state(FeedbackForm.comment)
    await state.set_data({"rating": callback_data.rating})
    await show(query, "Что понравилось, а что мешает? Напишите пару слов или пропустите.",
               kb.skip())


async def save(event, state: FSMContext, db, actor, comment):
    await services.add_feedback(db, actor.user_id, (await state.get_data())["rating"], comment)
    await state.clear()
    await show(event, "Спасибо за отзыв!")


async def with_comment(message: Message, state: FSMContext, db, actor):
    await save(message, state, db, actor, message.text)


async def without_comment(query: CallbackQuery, state: FSMContext, db, actor):
    await save(query, state, db, actor, None)


def create_router() -> Router:
    router = Router()
    router.callback_query.register(rate, kb.RateCb.filter())
    router.message.register(with_comment, FeedbackForm.comment, F.text)
    router.callback_query.register(without_comment, StateFilter(FeedbackForm.comment),
                                   F.data == "skip")
    return router

from aiogram.fsm.state import State, StatesGroup


class SubjectForm(StatesGroup):
    name = State()


class NewTask(StatesGroup):
    title = State()
    description = State()
    due = State()


class EditTask(StatesGroup):
    title = State()
    description = State()
    due = State()


class FeedbackForm(StatesGroup):
    comment = State()

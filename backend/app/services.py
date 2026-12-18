"""Бизнес-логика. Её вызывают и бот, и API, поэтому правила в них одинаковые.

Каждая функция принимает user_id владельца и ищет данные только среди его
записей (НФТ-6). Чужой объект неотличим от несуществующего.
"""
from dataclasses import dataclass
from datetime import date, datetime
from typing import Optional

from sqlalchemy import case, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from .config import today, utcnow
from .models import (
    AcquisitionChannel, ActivityLog, Feedback, Reminder, Subject, Task,
    TaskStatus, User, UserSubject,
)

SUBJECT_MAX = 64
TITLE_MAX = 200
DESCRIPTION_MAX = 1000
COMMENT_MAX = 500
DONE = "done"


class DomainError(Exception):
    """Понятная пользователю ошибка: неверные данные или нарушение правила."""


class NotFoundError(DomainError):
    pass


@dataclass(frozen=True)
class Actor:
    user_id: int
    first_name: str
    is_new: bool = False


# --- проверка данных -------------------------------------------------------

def clean_text(value: Optional[str], limit: int, what: str) -> str:
    text = " ".join((value or "").split())
    if not text:
        raise DomainError(f"{what}: нужен непустой текст.")
    if len(text) > limit:
        raise DomainError(f"{what}: не больше {limit} символов, сейчас {len(text)}.")
    return text


def clean_optional(value: Optional[str], limit: int, what: str) -> Optional[str]:
    text = (value or "").strip()
    if len(text) > limit:
        raise DomainError(f"{what}: не больше {limit} символов, сейчас {len(text)}.")
    return text or None


def check_due_date(value: Optional[date]) -> Optional[date]:
    # max: ограничение ck_task_due_date сравнивает срок с датой создания в UTC
    if value is not None and value < max(today(), utcnow().date()):
        raise DomainError("Срок не может быть в прошлом.")
    return value


def parse_due_date(text: Optional[str]) -> date:
    try:
        value = datetime.strptime((text or "").strip(), "%d.%m.%Y").date()
    except ValueError:
        raise DomainError(
            f"Не получилось прочитать дату. Формат ДД.ММ.ГГГГ, например {today():%d.%m.%Y}."
        ) from None
    return check_due_date(value)


# --- пользователь ----------------------------------------------------------

async def ensure_user(s: AsyncSession, telegram_id: int, first_name: str,
                      username: Optional[str]) -> Actor:
    """Находит пользователя по Telegram ID или создаёт его при первом входе (ФТ-1)."""
    first_name = (first_name or "").strip()[:100] or "Студент"
    query = select(User).where(User.telegram_id == telegram_id)
    user = await s.scalar(query)
    if user is None:
        user = User(telegram_id=telegram_id, first_name=first_name, username=username)
        s.add(user)
        try:
            await s.commit()
            return Actor(user.user_id, first_name, is_new=True)
        except IntegrityError:  # параллельный запрос успел раньше
            await s.rollback()
            user = (await s.scalars(query)).one()
    if (user.first_name, user.username) != (first_name, username):
        user.first_name, user.username = first_name, username
        await s.commit()
    return Actor(user.user_id, first_name)


async def log_start(s: AsyncSession, user_id: int) -> None:
    s.add(ActivityLog(user_id=user_id, event_type="start"))
    await s.commit()


async def set_channel(s: AsyncSession, user_id: int, code: str) -> bool:
    """Записывает канал привлечения один раз. Возвращает False, если код неизвестен."""
    channel_id = await s.scalar(
        select(AcquisitionChannel.channel_id).where(AcquisitionChannel.channel_code == code))
    if channel_id is None:
        return False
    user = await s.get_one(User, user_id)
    if user.channel_id is None:
        user.channel_id = channel_id
        await s.commit()
    return True


async def add_feedback(s: AsyncSession, user_id: int, rating: int,
                       comment: Optional[str]) -> None:
    if not 1 <= rating <= 5:
        raise DomainError("Оценка должна быть от 1 до 5.")
    s.add(Feedback(user_id=user_id, rating=rating,
                   comment_text=clean_optional(comment, COMMENT_MAX, "Комментарий")))
    await s.commit()


# --- предметы --------------------------------------------------------------

async def list_subjects(s: AsyncSession, user_id: int) -> list[UserSubject]:
    rows = await s.scalars(select(UserSubject).where(UserSubject.user_id == user_id))
    return sorted(rows, key=lambda row: row.name.casefold())


async def active_counts(s: AsyncSession, user_id: int) -> dict[int, int]:
    """Число невыполненных задач по каждому предмету пользователя."""
    rows = await s.execute(
        select(Task.user_subject_id, func.count())
        .join(UserSubject, Task.user_subject_id == UserSubject.user_subject_id)
        .join(TaskStatus, Task.status_id == TaskStatus.status_id)
        .where(UserSubject.user_id == user_id, TaskStatus.status_code != DONE)
        .group_by(Task.user_subject_id))
    return dict(rows.tuples().all())


async def get_subject(s: AsyncSession, user_id: int, user_subject_id: int) -> UserSubject:
    row = await s.scalar(
        select(UserSubject)
        .where(UserSubject.user_subject_id == user_subject_id, UserSubject.user_id == user_id)
        .execution_options(populate_existing=True))
    if row is None:
        raise NotFoundError("Предмет не найден.")
    return row


async def _catalog_subject(s: AsyncSession, name: str) -> Subject:
    title = name[0].upper() + name[1:]
    query = select(Subject).where(Subject.title == title)
    subject = await s.scalar(query)
    if subject is None:
        subject = Subject(title=title)
        s.add(subject)
        try:
            await s.commit()
        except IntegrityError:
            await s.rollback()
            subject = (await s.scalars(query)).one()
    return subject


async def save_subject(s: AsyncSession, user_id: int, name: str,
                       user_subject_id: Optional[int] = None) -> UserSubject:
    """Добавляет предмет (ФТ-2) или переименовывает существующий (ФТ-5)."""
    name = clean_text(name, SUBJECT_MAX, "Название предмета")
    duplicate = DomainError(f"Предмет «{name}» уже есть в списке. Введите другое название.")
    if user_subject_id is not None:
        await get_subject(s, user_id, user_subject_id)
    for other in await list_subjects(s, user_id):
        if other.user_subject_id != user_subject_id and other.name.casefold() == name.casefold():
            raise duplicate

    subject = await _catalog_subject(s, name)
    display_name = None if subject.title == name else name
    if user_subject_id is None:
        row = UserSubject(user_id=user_id, subject_id=subject.subject_id,
                          display_name=display_name)
        s.add(row)
        s.add(ActivityLog(user_id=user_id, event_type="subject_added"))
    else:
        row = await get_subject(s, user_id, user_subject_id)
        row.subject_id, row.display_name = subject.subject_id, display_name
    try:
        await s.commit()
    except IntegrityError:
        await s.rollback()
        raise duplicate from None
    return await get_subject(s, user_id, row.user_subject_id)


async def delete_subject(s: AsyncSession, user_id: int, user_subject_id: int) -> None:
    """Удаляет предмет; его задачи удаляет каскад внешнего ключа (ФТ-4)."""
    result = await s.execute(delete(UserSubject).where(
        UserSubject.user_subject_id == user_subject_id, UserSubject.user_id == user_id))
    await s.commit()
    if not result.rowcount:
        raise NotFoundError("Предмет не найден.")


# --- задачи ----------------------------------------------------------------

async def list_tasks(s: AsyncSession, user_id: int, scope: str = "active",
                     user_subject_id: Optional[int] = None) -> list[Task]:
    """scope: active — невыполненные по сроку (ФТ-9), done — выполненные, all — все."""
    query = (
        select(Task)
        .join(UserSubject, Task.user_subject_id == UserSubject.user_subject_id)
        .join(TaskStatus, Task.status_id == TaskStatus.status_id)
        .where(UserSubject.user_id == user_id)
    )
    if user_subject_id:
        query = query.where(Task.user_subject_id == user_subject_id)
    if scope == "active":
        query = query.where(TaskStatus.status_code != DONE)
    elif scope == "done":
        query = query.where(TaskStatus.status_code == DONE).order_by(Task.completed_at.desc())
    query = query.order_by(
        case((TaskStatus.status_code == DONE, 1), else_=0),
        case((Task.due_date.is_(None), 1), else_=0),
        Task.due_date, Task.task_id)
    return list(await s.scalars(query))


async def get_task(s: AsyncSession, user_id: int, task_id: int) -> Task:
    task = await s.scalar(
        select(Task)
        .join(UserSubject, Task.user_subject_id == UserSubject.user_subject_id)
        .where(Task.task_id == task_id, UserSubject.user_id == user_id)
        .execution_options(populate_existing=True))
    if task is None:
        raise NotFoundError("Задача не найдена.")
    return task


async def _status_id(s: AsyncSession, code: str) -> int:
    status_id = await s.scalar(select(TaskStatus.status_id).where(TaskStatus.status_code == code))
    if status_id is None:
        raise DomainError("Неизвестный статус задачи.")
    return status_id


async def create_task(s: AsyncSession, user_id: int, user_subject_id: int, title: str,
                      description: Optional[str] = None,
                      due_date: Optional[date] = None) -> Task:
    await get_subject(s, user_id, user_subject_id)  # предмет принадлежит студенту
    task = Task(
        user_subject_id=user_subject_id,
        status_id=await _status_id(s, "new"),
        title=clean_text(title, TITLE_MAX, "Название задачи"),
        description=clean_optional(description, DESCRIPTION_MAX, "Описание"),
        due_date=check_due_date(due_date),
    )
    s.add(task)
    s.add(ActivityLog(user_id=user_id, event_type="task_created"))
    await s.commit()
    return await get_task(s, user_id, task.task_id)


async def update_task(s: AsyncSession, user_id: int, task_id: int, changes: dict) -> Task:
    """Меняет переданные поля: title, description, due_date, user_subject_id, status."""
    task = await get_task(s, user_id, task_id)
    if "title" in changes:
        task.title = clean_text(changes["title"], TITLE_MAX, "Название задачи")
    if "description" in changes:
        task.description = clean_optional(changes["description"], DESCRIPTION_MAX, "Описание")
    if "user_subject_id" in changes and changes["user_subject_id"] != task.user_subject_id:
        with s.no_autoflush:
            await get_subject(s, user_id, changes["user_subject_id"])
        task.user_subject_id = changes["user_subject_id"]
    if "due_date" in changes and changes["due_date"] != task.due_date:
        task.due_date = check_due_date(changes["due_date"])
        # новый срок — новое напоминание
        await s.execute(delete(Reminder).where(Reminder.task_id == task_id))
    if "status" in changes and changes["status"] != task.status.status_code:
        task.status_id = await _status_id(s, changes["status"])
        task.completed_at = utcnow() if changes["status"] == DONE else None
        s.add(ActivityLog(user_id=user_id, event_type="status_changed"))
    await s.commit()
    return await get_task(s, user_id, task_id)


async def delete_task(s: AsyncSession, user_id: int, task_id: int) -> None:
    await get_task(s, user_id, task_id)
    await s.execute(delete(Task).where(Task.task_id == task_id))
    s.add(ActivityLog(user_id=user_id, event_type="task_deleted"))
    await s.commit()

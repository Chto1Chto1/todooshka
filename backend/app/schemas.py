from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel

from .models import Task, UserSubject

StatusCode = Literal["new", "in_progress", "done"]


class SubjectIn(BaseModel):
    name: str


class SubjectOut(BaseModel):
    id: int
    name: str
    active_tasks: int = 0

    @classmethod
    def of(cls, row: UserSubject, active_tasks: int = 0):
        return cls(id=row.user_subject_id, name=row.name, active_tasks=active_tasks)


class TaskCreate(BaseModel):
    subject_id: int
    title: str
    description: Optional[str] = None
    due_date: Optional[date] = None


class TaskUpdate(BaseModel):
    subject_id: Optional[int] = None
    title: Optional[str] = None
    description: Optional[str] = None
    due_date: Optional[date] = None
    status: Optional[StatusCode] = None


class TaskOut(BaseModel):
    id: int
    subject_id: int
    subject: str
    title: str
    description: Optional[str]
    due_date: Optional[date]
    status: StatusCode

    @classmethod
    def of(cls, task: Task):
        return cls(
            id=task.task_id, subject_id=task.user_subject_id, subject=task.user_subject.name,
            title=task.title, description=task.description, due_date=task.due_date,
            status=task.status.status_code)

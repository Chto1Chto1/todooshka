from typing import Literal, Optional

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from .. import services
from ..auth import current_user
from ..database import get_db
from ..schemas import TaskCreate, TaskOut, TaskUpdate

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


@router.get("", response_model=list[TaskOut])
async def get_tasks(scope: Literal["active", "done", "all"] = "active",
                    subject_id: Optional[int] = None,
                    user=Depends(current_user), db: AsyncSession = Depends(get_db)):
    return [TaskOut.of(t) for t in
            await services.list_tasks(db, user.user_id, scope, subject_id)]


@router.post("", response_model=TaskOut, status_code=201)
async def create_task(data: TaskCreate, user=Depends(current_user),
                      db: AsyncSession = Depends(get_db)):
    return TaskOut.of(await services.create_task(
        db, user.user_id, data.subject_id, data.title, data.description, data.due_date))


@router.patch("/{task_id}", response_model=TaskOut)
async def update_task(task_id: int, data: TaskUpdate, user=Depends(current_user),
                      db: AsyncSession = Depends(get_db)):
    changes = data.model_dump(exclude_unset=True)
    for field in ("subject_id", "status"):  # эти поля нельзя очистить
        if changes.get(field, ...) is None:
            del changes[field]
    if "subject_id" in changes:
        changes["user_subject_id"] = changes.pop("subject_id")
    return TaskOut.of(await services.update_task(db, user.user_id, task_id, changes))


@router.delete("/{task_id}", status_code=204)
async def delete_task(task_id: int, user=Depends(current_user),
                      db: AsyncSession = Depends(get_db)):
    await services.delete_task(db, user.user_id, task_id)

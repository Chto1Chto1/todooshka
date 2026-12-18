from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from .. import services
from ..auth import current_user
from ..database import get_db
from ..schemas import SubjectIn, SubjectOut

router = APIRouter(prefix="/api/subjects", tags=["subjects"])


@router.get("", response_model=list[SubjectOut])
async def get_subjects(user=Depends(current_user), db: AsyncSession = Depends(get_db)):
    counts = await services.active_counts(db, user.user_id)
    return [SubjectOut.of(row, counts.get(row.user_subject_id, 0))
            for row in await services.list_subjects(db, user.user_id)]


@router.post("", response_model=SubjectOut, status_code=201)
async def add_subject(data: SubjectIn, user=Depends(current_user),
                      db: AsyncSession = Depends(get_db)):
    return SubjectOut.of(await services.save_subject(db, user.user_id, data.name))


@router.patch("/{subject_id}", response_model=SubjectOut)
async def rename_subject(subject_id: int, data: SubjectIn, user=Depends(current_user),
                         db: AsyncSession = Depends(get_db)):
    row = await services.save_subject(db, user.user_id, data.name, subject_id)
    counts = await services.active_counts(db, user.user_id)
    return SubjectOut.of(row, counts.get(subject_id, 0))


@router.delete("/{subject_id}", status_code=204)
async def delete_subject(subject_id: int, user=Depends(current_user),
                         db: AsyncSession = Depends(get_db)):
    await services.delete_subject(db, user.user_id, subject_id)

"""What the first page tells about the job boards. Anyone may ask."""

from fastapi import APIRouter
from sqlalchemy import func, select

from careerpilot.api.schemas import NumbersOut
from careerpilot.core.db import SessionDep
from careerpilot.db.models import Job

router = APIRouter(tags=["numbers"])


@router.get("/numbers")
async def numbers(session: SessionDep) -> NumbersOut:
    """How many jobs are open right now, and how many employers have one."""
    from_boards = select(func.count(), func.count(Job.company_id.distinct())).where(
        Job.closed_at.is_(None), Job.added_by.is_(None)
    )
    open_jobs, employers = (await session.execute(from_boards)).one()
    return NumbersOut(open_jobs=open_jobs, employers=employers)

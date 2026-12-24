"""Searches that someone keeps under a name, with the number of jobs that are new in each."""

from fastapi import APIRouter
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert

from careerpilot.api.problems import NONE, Responses
from careerpilot.api.schemas import (
    ERROR_RESPONSES,
    ErrorOut,
    SavedSearchesOut,
    SavedSearchIn,
    SavedSearchOut,
)
from careerpilot.core.auth import CurrentUserDep
from careerpilot.core.db import SessionDep
from careerpilot.core.errors import ApiError
from careerpilot.db import repositories
from careerpilot.db.models import SavedSearch
from careerpilot.jobs.listing import Search, count_new
from careerpilot.jobs.search import read_viewer

router = APIRouter(prefix="/searches", tags=["searches"], responses=ERROR_RESPONSES)

MOST = 10
FULL: Responses = {409: {"model": ErrorOut, "description": "There's no room for another"}}


@router.get("")
async def list_searches(user: CurrentUserDep, session: SessionDep) -> SavedSearchesOut:
    searches = (
        await session.scalars(
            select(SavedSearch).where(SavedSearch.user_id == user.id).order_by(SavedSearch.id)
        )
    ).all()
    counts = (
        await count_new(session, await read_viewer(session, user.id), searches) if searches else []
    )
    items = [_out(each, new) for each, new in zip(searches, counts, strict=True)]
    return SavedSearchesOut(items=items, most=MOST)


@router.post("", responses=FULL)
async def save_search(
    body: SavedSearchIn, user: CurrentUserDep, session: SessionDep
) -> SavedSearchOut:
    """Under a name that's there already, these filters take the place of the ones it had."""
    await repositories.get_or_create_profile(session, user.id, user.email)
    others = select(func.count()).where(
        SavedSearch.user_id == user.id, func.lower(SavedSearch.name) != body.name.lower()
    )
    if (await session.scalar(others) or 0) >= MOST:
        raise ApiError(
            409, "too_many_searches", f"You can keep {MOST} searches. Delete one of them first."
        )
    values = {"name": body.name, "filters": body.filters.model_dump(exclude_defaults=True)}
    saved = await session.scalars(
        insert(SavedSearch)
        .values(user_id=user.id, **values)
        .on_conflict_do_update(
            index_elements=[SavedSearch.user_id, func.lower(SavedSearch.name)],
            set_=values | {"looked_at": func.now()},
        )
        .returning(SavedSearch)
    )
    search = saved.one()
    await session.commit()
    return _out(search, 0)


@router.post("/{search_id}/looked", status_code=204, responses=NONE)
async def looked(search_id: int, user: CurrentUserDep, session: SessionDep) -> None:
    """They've opened the new jobs in it, so from now on others are new."""
    seen = await session.execute(
        update(SavedSearch)
        .where(SavedSearch.id == search_id, SavedSearch.user_id == user.id)
        .values(looked_at=func.now())
        .returning(SavedSearch.id)
    )
    _must_be_there(seen.scalar())
    await session.commit()


@router.delete("/{search_id}", status_code=204, responses=NONE)
async def delete_search(search_id: int, user: CurrentUserDep, session: SessionDep) -> None:
    gone = await session.execute(
        delete(SavedSearch)
        .where(SavedSearch.id == search_id, SavedSearch.user_id == user.id)
        .returning(SavedSearch.id)
    )
    _must_be_there(gone.scalar())
    await session.commit()


def _must_be_there(search_id: int | None) -> None:
    if search_id is None:
        raise ApiError(404, "not_found", "This search isn't there any more.")


def _out(search: SavedSearch, new_jobs: int) -> SavedSearchOut:
    return SavedSearchOut(
        id=search.id,
        name=search.name,
        filters=Search.model_validate(search.filters),
        looked_at=search.looked_at,
        new_jobs=new_jobs,
    )

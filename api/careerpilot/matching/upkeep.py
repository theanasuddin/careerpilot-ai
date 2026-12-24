"""The scheduler's part of matching: vectors for new ads and changed profiles, then scores."""

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import ColumnElement, and_, exists, func, not_, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from careerpilot.core.config import Settings
from careerpilot.db.models import (
    DemoVisitor,
    JobRequirements,
    JobVector,
    MatchProfile,
    Preferences,
    Profile,
    ProfileItem,
    ProfileSkill,
)
from careerpilot.llm.router import EMBEDDERS, NoModelAvailable
from careerpilot.matching.meaning import EMBEDDER, embed_ads, embed_person
from careerpilot.matching.service import VERSION, refresh_matches

log = logging.getLogger(__name__)

PEOPLE_PER_TICK = 20
# A change carries the time its transaction began, and someone may have looked before it was
# saved. So changes count as new for a little longer.
_SAVING = timedelta(minutes=1)


@dataclass
class Upkeep:
    ads_embedded: int = 0
    people_scored: int = 0


async def keep_scores_fresh(
    session: AsyncSession, settings: Settings, time_left: Callable[[], bool]
) -> Upkeep:
    """Commits as it goes, so whatever is left waits for the next minute."""
    done = Upkeep()
    try:
        # First, because someone who has just saved their profile shouldn't wait for a long
        # queue of ads.
        for user_id in await _people(session, _text_changed()):
            await embed_person(session, settings, user_id)
        for model in EMBEDDERS:
            while time_left() and (count := await embed_ads(session, settings, model)):
                done.ads_embedded += count
    except NoModelAvailable as exc:
        # Scores work without vectors, only a little less well.
        log.info("No vectors for now: %s", exc)
    for user_id in await _people(session, _scores_old()):
        started = datetime.now(UTC)
        await refresh_matches(session, user_id)
        await session.execute(
            update(MatchProfile)
            .where(MatchProfile.user_id == user_id)
            .values(checked_at=started)
            .execution_options(synchronize_session=False)
        )
        await session.commit()
        done.people_scored += 1
        if not time_left():
            break
    return done


async def meet(session: AsyncSession, settings: Settings, user_id: uuid.UUID) -> None:
    """For someone whose scores are needed before their turn comes up in here: those are only
    complete with a vector of what they've just written."""
    try:
        for each in await _people(session, and_(Profile.user_id == user_id, _text_changed())):
            await embed_person(session, settings, each)
    except NoModelAvailable as exc:
        log.info("No vector for now: %s", exc)


async def _people(session: AsyncSession, condition: ColumnElement[bool]) -> list[uuid.UUID]:
    """People with something to compare who meet the condition, longest waiting first.
    Visitors of the demo get theirs when they look at a page."""
    has_something = or_(
        exists().where(ProfileSkill.user_id == Profile.user_id),
        exists().where(ProfileItem.user_id == Profile.user_id, ProfileItem.kind == "experience"),
    )
    rows = await session.scalars(
        select(Profile.user_id)
        .join(Preferences, Preferences.user_id == Profile.user_id)
        .outerjoin(MatchProfile, MatchProfile.user_id == Profile.user_id)
        .where(has_something, condition, ~exists().where(DemoVisitor.user_id == Profile.user_id))
        .order_by(MatchProfile.checked_at.asc().nulls_first(), Profile.user_id)
        .limit(PEOPLE_PER_TICK)
    )
    return list(rows)


def _text_changed() -> ColumnElement[bool]:
    changed = func.greatest(Profile.updated_at, Preferences.updated_at)
    return or_(
        MatchProfile.embedded_at.is_(None),
        MatchProfile.model != EMBEDDER.name,
        MatchProfile.embedded_at < changed + _SAVING,
    )


def _scores_old() -> ColumnElement[bool]:
    newest_ad = select(func.max(JobRequirements.read_at)).scalar_subquery()
    newest_vector = (
        select(func.max(JobVector.made_at))
        .where(JobVector.model == EMBEDDER.name)
        .scalar_subquery()
    )
    changed = func.greatest(
        Profile.updated_at,
        Preferences.updated_at,
        MatchProfile.embedded_at,
        newest_ad,
        newest_vector,
    )
    return or_(
        MatchProfile.checked_at.is_(None),
        MatchProfile.checked_at < changed + _SAVING,
        not_(MatchProfile.source.startswith(VERSION)),
    )

"""What the Jobs page lists: the filters that stand in its address, and the ones that someone
keeps under a name."""

from collections.abc import Sequence
from datetime import datetime
from typing import Annotated, Literal, NamedTuple

from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from careerpilot.db.models import Job, Match, Preferences, SavedSearch
from careerpilot.insights.market import jobs_within_reach
from careerpilot.jobs.search import (
    EmploymentType,
    FinnishChoice,
    JobFilters,
    KindChoice,
    Verdict,
    Viewer,
    WorkMode,
    with_details,
)
from careerpilot.jobs.visible import listed_for
from careerpilot.matching.words import Strength

Places = Literal["mine", "all"]
JobSort = Literal["fit", "new", "search"]
Word = Annotated[str, StringConstraints(max_length=100)]

# A pasted ad is someone's own choice, wherever the job is.
IN_PLACES = or_(Match.in_my_places, Job.added_by.is_not(None))


class Search(BaseModel):
    """What someone looks for on the Jobs page."""

    q: Annotated[str | None, Field(max_length=200)] = None
    country: Annotated[list[Word], Field(max_length=30)] = []
    work_mode: list[WorkMode] = []
    employment_type: list[EmploymentType] = []
    company: Annotated[list[Word], Field(max_length=60)] = []
    language: Annotated[list[Word], Field(max_length=10)] = []
    finnish: list[FinnishChoice] = []
    kind: list[KindChoice] = []
    fit: list[Strength] = []
    feedback: list[Verdict] = []
    skill: Annotated[list[Word], Field(max_length=10)] = []
    # Only the jobs that the Insights page counts.
    within_reach: bool = False
    posted_within: Annotated[int | None, Field(ge=1, le=90)] = None
    places: Places | None = None
    sort: JobSort | None = None

    @property
    def words(self) -> str | None:
        return (self.q or "").strip() or None


class Found(NamedTuple):
    """The jobs that a search finds, for a query made with `with_details`."""

    # Wherever they are, so that we can say how many there are in other places.
    everywhere: list[ColumnElement[bool]]
    places: Places

    @property
    def conditions(self) -> list[ColumnElement[bool]]:
        return [*self.everywhere, IN_PLACES] if self.places == "mine" else self.everywhere


class Lists:
    """Someone's lists of jobs, which leave out what they never want to see."""

    def __init__(self, session: AsyncSession, viewer: Viewer) -> None:
        self.session = session
        self.viewer = viewer
        self._usual: tuple[list[str], Places] | None = None
        self._reach: list[int] | None = None

    async def usual(self) -> tuple[list[str], Places]:
        """The employers they skip, and where they look unless they say otherwise."""
        if self._usual is None:
            row = (
                await self.session.execute(
                    select(Preferences.excluded_companies, Preferences.only_my_places).where(
                        Preferences.user_id == self.viewer.user_id
                    )
                )
            ).one_or_none()
            skipped, only_mine = row or ([], False)
            # Without scores we don't know which jobs are in someone's places.
            self._usual = skipped, "mine" if only_mine and self.viewer.matcher else "all"
        return self._usual

    async def find(self, search: Search, *, new_since: datetime | None = None) -> Found:
        """Jobs outside the person's places stay out unless `places` says otherwise or they pick
        a country themselves. Jobs they turned down only come up when `feedback` asks for
        them."""
        skipped, usual_places = await self.usual()
        if self.viewer.matcher is None:
            places: Places = "all"
        else:
            places = search.places or ("all" if search.country else usual_places)
        filters = JobFilters(
            q=search.words,
            countries=search.country,
            work_modes=search.work_mode,
            employment_types=search.employment_type,
            companies=search.company,
            skipped=skipped,
            languages=search.language,
            finnish=search.finnish,
            kinds=search.kind,
            fits=search.fit,
            feedback=search.feedback,
            skills=search.skill,
            posted_within=search.posted_within,
            new_since=new_since,
        )
        conditions = [listed_for(self.viewer.user_id), *filters.conditions()]
        if search.within_reach and self.viewer.matcher:
            if self._reach is None:
                self._reach = await jobs_within_reach(self.session, self.viewer)
            conditions.append(Job.id.in_(self._reach))
        return Found(conditions, places)


async def count_new(
    session: AsyncSession, viewer: Viewer, searches: Sequence[SavedSearch]
) -> list[int]:
    """For each of them, the jobs that came since the person last looked at the new ones."""
    if not searches:
        return []
    lists = Lists(session, viewer)
    counts = [
        func.count().filter(
            and_(
                *(
                    await lists.find(Search.model_validate(each.filters), new_since=each.looked_at)
                ).conditions
            )
        )
        for each in searches
    ]
    row = await session.execute(
        with_details(select(*counts), viewer.user_id)
        .select_from(Job)
        .where(Job.first_seen_at > min(each.looked_at for each in searches))
    )
    return list(row.one())

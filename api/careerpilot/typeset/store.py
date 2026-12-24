"""What someone chose, and what they have to put on paper."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from careerpilot.applications import board
from careerpilot.cv import store as cvs
from careerpilot.cv.document import compose
from careerpilot.db import repositories
from careerpilot.db.models import Application, ApplicationText, Job, Preferences, Profile
from careerpilot.profile.store import read_parts
from careerpilot.typeset.design import Choices
from careerpilot.typeset.paper import CvPaper, LetterPaper, sender_of


async def read_choices(session: AsyncSession, user_id: uuid.UUID) -> Choices:
    return Choices.model_validate(
        (await repositories.get_preferences(session, user_id)).document_design
    )


async def save_choices(session: AsyncSession, user_id: uuid.UUID, choices: Choices) -> None:
    """Commits."""
    values = {"document_design": choices.model_dump(mode="json", exclude_none=True)}
    await repositories.save_quietly(session, Preferences.user_id == user_id, values)


async def own_cv(session: AsyncSession, profile: Profile) -> CvPaper:
    """The whole profile, for no job in particular."""
    cv = compose(profile, await read_parts(session, profile.user_id))
    return CvPaper(cv, sender_of(profile))


async def cv_for(session: AsyncSession, application: Application) -> CvPaper:
    """With the changes for this job that were accepted."""
    cv = (await cvs.look(session, application)).final
    job = await session.get_one(Job, application.job_id)
    profile = await session.get_one(Profile, application.user_id)
    return CvPaper(cv, sender_of(profile), company=job.company_name)


async def letter_for(
    session: AsyncSession, application: Application, letter: ApplicationText
) -> LetterPaper:
    # Both have the same headline at the top, so they go together.
    cv = await cv_for(session, application)
    job = await session.get_one(Job, application.job_id)
    return LetterPaper(
        text=letter.body,
        sender=cv.sender,
        headline=cv.headline,
        job=job.title,
        company=job.company_name,
        place=job.location_text or "",
        on=await board.today_for(session, application.user_id),
    )


async def last_letter(
    session: AsyncSession, user_id: uuid.UUID, application_id: uuid.UUID | None = None
) -> tuple[Application, ApplicationText] | None:
    """The one for an application, or else the one they worked on last."""
    found = (
        select(Application, ApplicationText)
        .join(ApplicationText, ApplicationText.application_id == Application.id)
        .where(
            Application.user_id == user_id,
            ApplicationText.kind == "letter",
            ApplicationText.body != "",
        )
        .order_by(ApplicationText.updated_at.desc())
        .limit(1)
    )
    if application_id:
        found = found.where(Application.id == application_id)
    row = (await session.execute(found)).first()
    return (row[0], row[1]) if row else None

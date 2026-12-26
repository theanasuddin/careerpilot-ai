"""What someone chose, what they have to put on paper, and how much of it."""

import uuid
from collections.abc import Collection

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.applications import board
from landswell.cv import store as cvs
from landswell.cv.document import compose
from landswell.cv.wording import Headed, PaperLanguage, language_of
from landswell.db import repositories
from landswell.db.models import (
    Application,
    ApplicationText,
    Document,
    Job,
    Preferences,
    Profile,
    Signature,
)
from landswell.documents.headings import headings_in
from landswell.profile.store import read_parts
from landswell.typeset.advice import Advice, advise, years_of_work
from landswell.typeset.design import Choices
from landswell.typeset.ink import Ink
from landswell.typeset.paper import CvPaper, LetterPaper, sender_of
from landswell.typeset.reading import is_odd


async def read_choices(session: AsyncSession, user_id: uuid.UUID) -> Choices:
    return Choices.model_validate(
        (await repositories.get_preferences(session, user_id)).document_design
    )


async def save_choices(session: AsyncSession, user_id: uuid.UUID, choices: Choices) -> None:
    """Commits."""
    values = {"document_design": choices.model_dump(mode="json", exclude_none=True)}
    await repositories.save_quietly(session, Preferences.user_id == user_id, values)


async def read_signature(session: AsyncSession, user_id: uuid.UUID) -> Ink | None:
    ink = await session.scalar(select(Signature.ink).where(Signature.user_id == user_id))
    return Ink.model_validate(ink) if ink else None


async def save_signature(session: AsyncSession, user_id: uuid.UUID, ink: Ink | None) -> None:
    """Instead of the one before, if there was one. None only takes that away. The caller
    commits."""
    if ink is None:
        await session.execute(delete(Signature).where(Signature.user_id == user_id))
    else:
        values = {"ink": ink.model_dump(mode="json")}
        await session.execute(
            insert(Signature)
            .values(user_id=user_id, **values)
            .on_conflict_do_update(index_elements=[Signature.user_id], set_=values)
        )


async def own_cv(session: AsyncSession, profile: Profile) -> CvPaper:
    """The whole profile, for no job in particular."""
    cv = compose(profile, await read_parts(session, profile.user_id))
    return CvPaper(cv, sender_of(profile))


async def cv_for(session: AsyncSession, application: Application) -> CvPaper:
    """With the changes for this job that were accepted."""
    cv = (await cvs.look(session, application)).final
    job = await session.get_one(Job, application.job_id)
    profile = await session.get_one(Profile, application.user_id)
    return CvPaper(cv, sender_of(profile), job.title, job.company_name)


async def advice_on(session: AsyncSession, user_id: uuid.UUID, length: float) -> Advice | None:
    """For a CV that takes so many pages in the design they chose."""
    uploaded = await _uploaded(session, user_id)
    items = (await read_parts(session, user_id)).items
    today = await board.today_for(session, user_id)
    return advise(length, uploaded.pages if uploaded else None, years_of_work(items, today))


async def headings_they_had(
    session: AsyncSession, user_id: uuid.UUID, parts: Collection[Headed]
) -> dict[PaperLanguage, dict[Headed, str]]:
    """What the CV they uploaded calls these parts, in its language, when that's not what we'd
    call them. What employers' software may not know isn't worth keeping."""
    uploaded = await _uploaded(session, user_id)
    if uploaded is None:
        return {}
    language, found = headings_in(uploaded.plain_text, parts)
    known: dict[Headed, str] = {part: said for part, said in found.items() if not is_odd(said)}
    return {language: known} if known else {}


async def _uploaded(session: AsyncSession, user_id: uuid.UUID) -> Document | None:
    """The CV that their profile came from."""
    return await session.scalar(
        select(Document)
        .where(Document.user_id == user_id, Document.applied_at.is_not(None))
        .order_by(Document.applied_at.desc())
        .limit(1)
    )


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
        written=language_of(letter.body),
        ink=await read_signature(session, application.user_id),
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

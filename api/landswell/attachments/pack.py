"""One application's files: the letter, the CV, and what goes along with them."""

import io
import uuid
import zipfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from landswell.attachments import service
from landswell.attachments.advice import Job, Missing, called, missing, sorted_out, warnings
from landswell.attachments.asked import Asked, asked_in
from landswell.attachments.kinds import file_names, label
from landswell.cv import store as cvs
from landswell.cv.wording import WORDINGS
from landswell.db.models import Application, Attachment, JobRequirements, Profile
from landswell.db.models import Job as JobRow
from landswell.letters.store import letter_of
from landswell.reading.language_names import LANGUAGE_NAMES
from landswell.typeset.design import Choices
from landswell.typeset.paper import CvPaper, LetterPaper, file_name
from landswell.typeset.store import cv_for, letter_for, read_choices

LETTER, CV = "letter", "cv"
# About the CV, by how far it is for this job
_WHY_CV: Mapping[str | None, str] = {
    None: "Your profile, with what this job asks for on top.",
    "writing": "Suggestions for it are on their way.",
    "open": "Some suggestions for it are waiting for your yes or no.",
    "ready": "It has your changes for this job.",
}


@dataclass(frozen=True)
class Part:
    # "letter", "cv" or the ID of a document
    key: str
    # "Work certificate, Saunavuoro"
    label: str
    # With its ending
    name: str
    chosen: bool
    suggested: bool
    why: str
    # Without it, there's nothing to download yet.
    ready: bool = True
    paper: Attachment | None = None


@dataclass(frozen=True)
class Pack:
    asked: Asked
    parts: tuple[Part, ...]
    missing: tuple[Missing, ...]
    notes: tuple[str, ...]
    # Whether they picked the parts themselves.
    is_theirs: bool
    # "Mira-Lind-Application-Kaarnavene-Labs", for all of it together
    name: str
    letter: LetterPaper | None
    cv: CvPaper

    @property
    def goes_out(self) -> list[Part]:
        return [part for part in self.parts if part.chosen and part.ready]


async def pack_for(session: AsyncSession, application: Application) -> Pack:
    job = await session.get_one(JobRow, application.job_id)
    needs = await session.get(JobRequirements, application.job_id)
    profile = await session.get_one(Profile, application.user_id)
    choices = await read_choices(session, application.user_id)
    asked = asked_in(job.description_text)
    text = await letter_of(session, application)
    # A letter that's still a draft isn't ready to go anywhere.
    approved = text if text and text.status == "approved" else None
    letter = await letter_for(session, application, approved) if approved else None
    cv = await cv_for(session, application)
    papers = await service.all_of(session, application.user_id)
    told = sorted_out(
        asked,
        Job(
            countries=job.countries,
            language=job.language,
            must=needs.must if needs else (),
            languages=needs.languages if needs else (),
        ),
        papers,
    )
    picked = application.pack
    how_far = (await cvs.standings(session, application.user_id)).get(application.id)
    written = letter.written if letter else cv.written
    names = file_names(cv.sender.name, [called(each.paper) for each in told], written)
    parts = (
        _letter(asked, letter, cv, choices, picked, is_draft=bool(text and text.body)),
        Part(
            CV,
            label=WORDINGS["en"].cv,
            name=_named(cv, choices),
            chosen=picked.get(CV, True) if picked else True,
            suggested=True,
            why=_WHY_CV[how_far.state if how_far else None],
        ),
        *(
            Part(
                str(each.paper.id),
                label=label(called(each.paper)),
                name=f"{name}.pdf",
                chosen=str(each.paper.id) in picked["attachments"] if picked else each.suggested,
                suggested=each.suggested,
                why=each.why,
                paper=each.paper,
            )
            for each, name in zip(told, names, strict=True)
        ),
    )
    chosen = [part.paper for part in parts if part.paper and part.chosen]
    both = LetterPaper(
        "", cv.sender, "", job.title, job.company_name, "", profile.updated_at.date(),
        written=written, with_cv=True,
    )  # fmt: skip
    return Pack(
        asked=asked,
        parts=parts,
        missing=tuple(
            missing(
                asked,
                papers,
                in_finland=profile.country == "Finland" or "FI" in job.countries,
                links=profile.links,
                headings=[own["heading"] for own in profile.own_sections],
            )
        ),
        notes=(*_languages(asked, letter, cv), *warnings(chosen, one_file=bool(asked.one_file))),
        is_theirs=picked is not None,
        name=file_name(both, choices.design(written).file_names),
        letter=letter,
        cv=cv,
    )


def _named(paper: CvPaper | LetterPaper, choices: Choices) -> str:
    return f"{file_name(paper, choices.design(paper.written).file_names)}.pdf"


def _letter(
    asked: Asked,
    letter: LetterPaper | None,
    cv: CvPaper,
    choices: Choices,
    picked: Mapping[str, Any] | None,
    *,
    is_draft: bool,
) -> Part:
    if letter is None:
        why = "Approve it, and it comes along." if is_draft else "There's none for this job yet."
    elif asked.no_letter:
        why = "The ad says it can do without one."
    elif ask := asked.ask_for("letter"):
        why = "The ad says you can add it." if ask.optional else "The ad asks for it."
    else:
        why = "The ad doesn't mention one, and a good letter helps."
    suggested = asked.no_letter is None
    return Part(
        LETTER,
        label="Cover letter",
        name=_named(letter, choices) if letter else "",
        chosen=picked.get(LETTER, True) if picked else suggested,
        suggested=suggested,
        why=why,
        ready=letter is not None,
    )


def _languages(asked: Asked, letter: LetterPaper | None, cv: CvPaper) -> list[str]:
    """What isn't in the language that the ad wants."""
    if asked.written is None:
        return []
    papers: list[tuple[str, CvPaper | LetterPaper]] = [("CV", cv)]
    if letter:
        papers.insert(0, ("letter", letter))
    return [
        f"The ad wants everything in {LANGUAGE_NAMES[asked.written]}, and your {what} is in "
        f"{LANGUAGE_NAMES[paper.written]}."
        for what, paper in papers
        if paper.written != asked.written
    ]


async def choose(
    session: AsyncSession,
    application: Application,
    *,
    letter: bool,
    cv: bool,
    attachments: Sequence[uuid.UUID],
) -> None:
    """What they want to send, whatever we'd suggest. Documents that aren't theirs are left out.
    The caller commits."""
    own = {paper.id for paper in await service.all_of(session, application.user_id)}
    picked = [str(each) for each in dict.fromkeys(attachments) if each in own]
    application.pack = {LETTER: letter, CV: cv, "attachments": picked}


def as_zip(files: Sequence[tuple[str, bytes]]) -> bytes:
    """PDFs are packed already, so nothing gets smaller and it's done at once."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as folder:
        for name, data in files:
            folder.writestr(name, data)
    return out.getvalue()

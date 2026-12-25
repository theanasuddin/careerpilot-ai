"""The made-up person of the demo on paper, for people who have nothing of their own to look at
yet, and for the pictures of the styles."""

import uuid
from dataclasses import replace
from datetime import date
from typing import get_args

from landswell.cv.document import compose
from landswell.cv.wording import PaperLanguage
from landswell.db.models import Profile, ProfileItem, ProfileLanguage, ProfileSkill
from landswell.demo.story import BOARD, HARBOURS, WIND
from landswell.documents.naming import FileNames
from landswell.profile.sample import (
    SAMPLE_ITEMS,
    SAMPLE_LANGUAGES,
    SAMPLE_PROFILE,
    SAMPLE_SKILLS,
)
from landswell.profile.store import ProfileParts
from landswell.typeset.paper import CvPaper, LetterPaper, file_name, sender_of


def example_cv(today: date) -> CvPaper:
    profile = Profile(
        user_id=uuid.uuid4(),
        email="mira@example.com",
        links=["https://mira.example.com", "https://code.example.com/mira"],
        **SAMPLE_PROFILE,
    )
    parts = ProfileParts(
        items=[
            ProfileItem(kind=kind, position=position, **item.model_dump())
            for kind, items in SAMPLE_ITEMS.items()
            for position, item in enumerate(items)
        ],
        skills=[
            ProfileSkill(name=name, slug=name.lower(), position=position)
            for position, name in enumerate(SAMPLE_SKILLS)
        ],
        languages=[
            ProfileLanguage(code=language.code, level=language.level, position=position)
            for position, language in enumerate(SAMPLE_LANGUAGES)
        ],
    )
    return CvPaper(compose(profile, parts, today=today), sender_of(profile))


def example_letter(today: date) -> LetterPaper:
    cv = example_cv(today)
    return LetterPaper(
        text=BOARD[WIND].texts[0].text,
        sender=cv.sender,
        headline=cv.headline,
        job=WIND.title,
        company=WIND.company,
        place=WIND.location,
        on=today,
    )


def example_names(name: str | None, written: PaperLanguage, today: date) -> dict[FileNames, str]:
    """What the file with someone's CV for a job could be called."""
    paper = example_cv(today)
    paper = CvPaper(
        replace(paper.cv, written=written),
        replace(paper.sender, name=name or paper.sender.name),
        HARBOURS.title,
        HARBOURS.company,
    )
    return {says: f"{file_name(paper, says)}.pdf" for says in get_args(FileNames)}

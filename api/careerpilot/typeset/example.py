"""The made-up person of the demo on paper, for people who have nothing of their own to look at
yet, and for the pictures of the styles."""

import uuid
from datetime import date

from careerpilot.cv.document import compose
from careerpilot.db.models import Profile, ProfileItem, ProfileLanguage, ProfileSkill
from careerpilot.demo.story import BOARD, WIND
from careerpilot.profile.sample import (
    SAMPLE_ITEMS,
    SAMPLE_LANGUAGES,
    SAMPLE_PROFILE,
    SAMPLE_SKILLS,
)
from careerpilot.profile.store import ProfileParts
from careerpilot.typeset.paper import CvPaper, LetterPaper, sender_of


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

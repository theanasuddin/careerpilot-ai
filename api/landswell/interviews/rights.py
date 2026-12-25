"""What nobody has to answer in an interview, and what they have to say about the pay.

These are rules in Finland, with where they stand. Elsewhere they differ, so the app only shows
them for jobs there.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date

from landswell.db.models import Job
from landswell.reading.language_names import LANGUAGE_NAMES

FINLAND = "FI"
# From then on employers have to name the pay in good time.
PAY_IS_NAMED = date(2027, 1, 1)


@dataclass(frozen=True)
class Note:
    title: str
    text: str
    # Who says so, and where.
    source: str | None = None
    url: str | None = None


def good_to_know(job: Job, on: date) -> Iterator[Note]:
    """`on` is the day of the interview."""
    if job.language != "en" and job.language in LANGUAGE_NAMES:
        name = LANGUAGE_NAMES[job.language]
        yield Note(
            f"They may talk {name} with you",
            f"The ad is in {name}. Say two or three of your answers in it, aloud. If you'd "
            "rather talk English, ask them before the day.",
        )
    if FINLAND not in (job.countries or ()):
        return
    yield Note(
        "What you needn't answer",
        "They may only ask what matters for the work. Pregnancy, plans for children, family, "
        "religion, politics, health that has nothing to do with the job: you can say that you'd "
        "rather talk about the work.",
        "Service Union United PAM",
        "https://www.pam.fi/en/working-life/guide-to-working-life/changes-in-life/job-interview/"
        "rules-of-job-interviews/",
    )
    if on >= PAY_IS_NAMED:
        yield Note(
            "The pay",
            "Since 1 January 2027 they have to tell you the pay, or its range, in good time before "
            "you talk about it. They can't ask what you earn now or earned before.",
            "Littler",
            _LITTLER,
        )
    else:
        yield Note(
            "The pay",
            "From 1 January 2027 employers have to name the pay, or its range, before you talk "
            "about it. Until then, ask for the range yourself.",
            "Littler",
            _LITTLER,
        )


_LITTLER = (
    "https://www.littler.com/news-analysis/asap/"
    "finland-delivers-pay-transparency-legislation-time-holidays"
)

# What a question may not go into, whoever makes it up. A model gets no say in this.
_PRIVATE = re.compile(
    r"\b(?:pregnan\w+|matern\w+|patern\w+|parental|children|kids?|famil(?:y|ies)|married|marriage|"
    r"marital|spouse|husband|wife|partner's|boyfriend|girlfriend|childcare|"
    r"religio\w*|church|faith|god|political\w*|politics|vote[ds]?|trade union|union member\w*|"
    r"sexual\w*|gender|gay|lesbian|"
    r"health|illness\w*|disease|disabilit\w+|sick leave|medication|diagnos\w+|therapy|"
    r"alcohol|drink|drugs?|smok\w+|"
    r"age|old are you|born|birth\w*|ethnic\w*|race|nationalit\w+|citizenship|native country|"
    r"where are you (?:really |originally )?from|accent|"
    r"military service|criminal|convict\w*|debts?|credit history)\b",
    re.IGNORECASE,
)
# "Family of products", "a race condition", "health check", "drug discovery" are about the work.
_AT_WORK = re.compile(
    r"\b(?:race conditions?|health (?:check|data|care|tech|app|service|system|sector|record)s?|"
    r"healthcare|family of \w+|drug (?:discovery|development)|parental control\w*|"
    r"child process\w*|children of (?:a|the) \w+|age of (?:the )?data|"
    r"partner's (?:api|system|data))\b",
    re.IGNORECASE,
)


def is_private(question: str) -> bool:
    """Whether it goes into something they may not ask, or that has nothing to do with work."""
    return _PRIVATE.search(_AT_WORK.sub(" ", question)) is not None

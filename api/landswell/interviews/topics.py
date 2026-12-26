"""What an interview for a job is likely to come to, and what on the profile helps with each.

Rules choose, so nothing important is left out and every question says why it's there. A model
only finds better words for them (wording.py). What helps is looked up each time someone opens
the page, so it always fits the profile as it is.
"""

import re
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from landswell.db.models import Interview
from landswell.interviews.duties import THE_WORK, asked_about, duties_in, says_enough, shown_by
from landswell.interviews.planned import Kind
from landswell.letters.claims import Entry, Gap, Grounds
from landswell.letters.everyday import in_common
from landswell.letters.ideas import WORK
from landswell.letters.plan import (
    EVERYDAY_TOOLS,
    FIELDS,
    Chooser,
    Told,
    gaps_in,
    result_in,
    worth_of,
)
from landswell.letters.questions import only_they_know, story_asked_for
from landswell.letters.sources import MUST, BothSides
from landswell.letters.stories import Story, that_answer
from landswell.letters.text import as_people_say
from landswell.llm.grounding import Line, skills_in
from landswell.matching.evidence import level_name, years_label
from landswell.matching.explain import shortened
from landswell.matching.related import nearest
from landswell.profile.shapes import StoryTopic
from landswell.reading.language_names import LANGUAGE_NAMES
from landswell.reading.skills import (
    catalog,
    in_a_sentence,
    is_a_kind_of_work,
    skill_named,
    with_implied,
)

Topic = Literal[
    "opening", "motive", "work", "skill", "story", "gap", "language", "practical", "for_them", "own"
]
THE_EMPLOYER = "The employer"
MOST_WORK, MOST_SKILLS, MOST_GAPS, MOST_STORIES = 3, 2, 2, 2
# How many of their own lines go with a question.
MOST_TOLD = 2
# A line has to share this much with what the ad says: two words that say something, say.
ALIKE_ENOUGH = 1.5


@dataclass(frozen=True)
class Asked:
    """A question that's likely to come up."""

    topic: Topic
    question: str
    # What it's about within the topic: a skill, a kind of story, "salary".
    about: str = ""
    # What they'd ask next.
    then_ask: str | None = None
    # The line of the ad behind it. Without a `where`, it's our own reason.
    why: Line | None = None


@dataclass(frozen=True)
class Point:
    """Something to say in an answer, or something that only the person knows."""

    # Ready to say, a line of the profile, a line of the ad, what they've said somewhere else,
    # or a gap that they have to fill.
    kind: Literal["say", "profile", "ad", "yours", "you"]
    # "What you've done"
    label: str
    text: str
    # "Data engineer, Kuura Retail, since March 2024"
    where: str | None = None


def likely_questions(sides: BothSides) -> list[Asked]:
    """In the order they come up when nobody knows what kind of talk it is."""
    grounds = sides.grounds
    chooser = Chooser(grounds)
    work = list(_work(sides, chooser))
    return [
        Asked(
            "opening",
            "Tell us about yourself.",
            then_ask="What made you apply for this job?",
            why=Line("It's how nearly every interview begins."),
        ),
        _motive(grounds),
        *work,
        *_skills(grounds, chooser, work),
        *_gaps(sides),
        *_stories(grounds),
        *_languages(sides),
        *_practical(sides),
    ]


# The topics


def _motive(grounds: Grounds) -> Asked:
    said = next((line for line in grounds.ad if line.where == THE_EMPLOYER), None)
    return Asked(
        "motive",
        f"Why do you want to work at {as_people_say(grounds.company)}?",
        then_ask="What do you know about what we do?",
        why=said or Line("They want to hear whether you've read about them."),
    )


def _work(sides: BothSides, chooser: Chooser) -> Iterator[Asked]:
    """The duties that matter most. An ad names the main ones first."""
    listed = duties_in(sides)
    asked_for = [line for line in sides.grounds.ad if line.where == MUST and says_enough(line.text)]
    lines = listed or asked_for

    def worth(at: int) -> float:
        wanted = sum(1 for slug in skills_in(lines[at].text) if chooser.wanted.get(slug, 0) >= 2)
        return max(4 - at, 0) + min(wanted, 2)

    chosen = sorted(sorted(range(len(lines)), key=worth, reverse=True)[:MOST_WORK])
    for turn, at in enumerate(chosen):
        said = lines[at].text
        yield Asked(
            "work",
            asked_about(said, turn) if listed else shown_by(said),
            then_ask="What was the hardest part?",
            why=lines[at],
        )


def _skills(grounds: Grounds, chooser: Chooser, work: Sequence[Asked]) -> Iterator[Asked]:
    """What the ad insists on and the person knows, apart from what the duties bring up."""
    names = catalog().skills
    covered = {slug for each in work if each.why for slug in skills_in(each.why.text)}
    known = [
        slug
        for slug in chooser.wanted
        if slug in grounds.skills and slug in names and _can_be_asked(names[slug].name)
    ]
    first = {slug: _first_line_with(slug, grounds.ad) for slug in known}
    known.sort(
        key=lambda slug: (
            is_a_kind_of_work(names[slug].name),
            slug in covered,
            -chooser.wanted[slug],
            first[slug],
            slug,
        )
    )
    chosen: list[str] = []
    for slug in known:
        # PostgreSQL brings up SQL as well.
        if len(chosen) < MOST_SKILLS and not any(
            slug in with_implied({one}) or one in with_implied({slug}) for one in chosen
        ):
            chosen.append(slug)
    for slug in chosen:
        name = in_a_sentence(names[slug].name)
        yield Asked(
            "skill",
            f"What have you done with {name}?"
            if is_a_kind_of_work(names[slug].name)
            else f"Where have you used {name}, and for what?",
            about=slug,
            then_ask="What would you do differently today?",
            why=_line_with(slug, grounds.ad),
        )


def _can_be_asked(name: str) -> bool:
    """Everyone has done a little "back-end development", so nobody asks it that way."""
    return name in FIELDS or not (name in EVERYDAY_TOOLS or is_a_kind_of_work(name))


def _first_line_with(slug: str, ad: Sequence[Line]) -> int:
    return next((at for at, line in enumerate(ad) if slug in skills_in(line.text)), len(ad))


def _line_with(slug: str, ad: Sequence[Line]) -> Line | None:
    lines = [line for line in ad if line.where and slug in skills_in(line.text)]
    return next((line for line in lines if line.where == MUST), next(iter(lines), None))


def _gaps(sides: BothSides) -> Iterator[Asked]:
    """What the ad insists on and the profile doesn't show."""
    grounds, asked = sides.grounds, 0
    for gap in _gaps_of(sides):
        if (asked := asked + 1) > MOST_GAPS:
            return
        slugs = {skill.slug for name in gap.names if (skill := skill_named(name))}
        why = next((line for slug in slugs if (line := _line_with(slug, grounds.ad))), None)
        either = " or ".join(gap.names)
        yield Asked(
            "gap",
            f"Have you done any {either}?"
            if gap.said.startswith("I haven't done any")
            else f"Have you worked with {either}?",
            about=either,
            then_ask="How would you get going with it?",
            why=why or Line(f"The ad asks for {either}, and your profile doesn't show it."),
        )
    years = sides.found.years
    if asked < MOST_GAPS and years and years - grounds.years >= 1:
        yield Asked(
            "gap",
            "Do you have enough experience for this job?",
            about=YEARS,
            then_ask="What would you need help with at first?",
            why=Line(
                f"The ad asks for {years} years, and your profile has "
                f"{_about(grounds.years)} of related work."
            ),
        )


YEARS = "years"


def _about(years: float) -> str:
    said = years_label(years)
    return said if said.startswith("less") else f"about {said}"


def _gaps_of(sides: BothSides) -> list[Gap]:
    """Each thing that's missing once, however often the ad asks for it."""
    found = gaps_in(sides.found.must or (), sides.person.skills, sides.grounds.ad)
    seen: set[str] = set()
    kept: list[Gap] = []
    for gap in found:
        if seen.isdisjoint(gap.names):
            kept.append(gap)
        seen.update(gap.names)
    return kept


# Stories


@dataclass(frozen=True)
class _Story:
    question: str
    then_ask: str
    # What in an ad brings it up, and what on a profile may be such a story.
    in_ads: re.Pattern[str]
    on_profiles: re.Pattern[str]


def _any(words: str) -> re.Pattern[str]:
    return re.compile(rf"\b(?:{words})", re.IGNORECASE)


_NOTHING = re.compile(r"(?!)")
STORIES: Mapping[str, _Story] = {
    "disagree": _Story(
        "Tell us about a time you disagreed with someone at work.",
        "How do you get on with them now?",
        _any(
            r"collaborat|team ?(?:work|player|spirit)|cross-functional|feedback|yhteistyö|samarbet"
        ),
        _NOTHING,
    ),
    "explain": _Story(
        "Tell us about a time you had to explain something technical to people outside your field.",
        "How did you know they'd understood it?",
        _any(r"communicat|stakeholder|present|non-technical|viestint|vuorovaikut|kommunik"),
        _any(r"present|taught|teach|train|explain|report|workshop|document|stakeholder"),
    ),
    "own": _Story(
        "Tell us about something you took charge of without being asked.",
        "How did the others see it?",
        _any(r"ownership|initiative|proactiv|self-|independen|autonom|oma-aloit|itsenäi|självständ"),
        _any(r"led|lead|started|founded|set up|introduced|proposed|own"),
    ),
    "learn": _Story(
        "What have you had to learn quickly, and how did you go about it?",
        "What do you still find hard about it?",
        _any(r"learn|curio|new technolog|growth|develop yourself|oppi|nyfiken|utveckla"),
        _any(r"learn|new|first|moved|migrat|switched"),
    ),
    "pressure": _Story(
        "Tell us about a deadline that was hard to meet.",
        "What did you leave out?",
        _any(r"deadline|fast-paced|pressure|priorit|hectic|start-?up|paine|deadlin|tempo"),
        _any(r"deadline|weeks|days|launch|release|on time|in time"),
    ),
    "quality": _Story(
        "Tell us about something that broke in production.",
        "What did you change so that it wouldn't happen again?",
        _any(r"quality|reliab|on-?call|incident|monitor|production|laatu|kvalitet|robust"),
        _any(r"incident|outage|bugs?\b|errors?\b|fail|monitor|on-?call|alert"),
    ),
    "help": _Story(
        "Tell us about a time you helped a colleague get better at something.",
        "How did you notice that it worked?",
        _any(r"mentor|coach|junior|knowledge shar|support (?:your )?colleagues|mentoroi"),
        _any(r"mentor|coach|taught|teach|help|onboard|train|supervis"),
    ),
    "users": _Story(
        "Tell us about a time when people needed something else than what they'd asked for.",
        "How did you find out?",
        _any(r"customer|client|user|product mind|asiakas|kund|käyttäj|användar"),
        _any(r"customer|client|user|feedback"),
    ),
    "change": _Story(
        "Tell us about a plan that changed halfway.",
        "What would you do sooner next time?",
        _any(r"agile|ambigu|uncertain|changing|flexib|adapt|muutos|förändring"),
        _any(r"moved|migrat|replaced|rewrote|chang|redesign"),
    ),
    "mistake": _Story(
        "Tell us about something that went wrong because of you.",
        "What do you do differently since then?",
        _NOTHING,
        _any(r"incident|outage|post-?mortem|rolled back|recover"),
    ),
}  # fmt: skip
# When the ad says nothing about how people work there. These two come up everywhere.
_ANYWHERE = ("disagree", "mistake")


def _stories(grounds: Grounds) -> Iterator[Asked]:
    lines = [line for line in grounds.ad if line.where and line.where != THE_EMPLOYER]

    def told_by(name: str) -> list[Line]:
        return [line for line in lines if STORIES[name].in_ads.search(line.text)]

    fit = [name for name in STORIES if told_by(name)]
    fit.sort(key=lambda name: -sum(2 if line.where == MUST else 1 for line in told_by(name)))
    for name in list(dict.fromkeys([*fit, *_ANYWHERE]))[:MOST_STORIES]:
        said = next(iter(sorted(told_by(name), key=lambda line: line.where != MUST)), None)
        story = STORIES[name]
        yield Asked(
            "story",
            story.question,
            about=name,
            then_ask=story.then_ask,
            why=said or Line("They like to hear how you've handled things before."),
        )


# Languages and the practical matters

# "Could we go on in Finnish for a moment?"
_GO_ON: Mapping[str, str] = {
    "fi": "Voisimmeko jatkaa hetken suomeksi?",
    "sv": "Kan vi fortsätta på svenska en stund?",
    "de": "Können wir kurz auf Deutsch weitermachen?",
    "da": "Kan vi fortsætte på dansk et øjeblik?",
    "no": "Kan vi fortsette på norsk en liten stund?",
    "nl": "Zullen we even in het Nederlands verdergaan?",
    "en": "Shall we go on in English for a while?",
}


def _languages(sides: BothSides) -> Iterator[Asked]:
    """One that the ad asks for, apart from the one it's written in."""
    speaks = sides.person.languages
    for need in sides.found.languages or ():
        codes = [code for code in need["codes"] if code in LANGUAGE_NAMES]
        if need["need"] == "not_required" or not codes or sides.job.language in codes:
            continue
        code = next((code for code in codes if code in speaks), codes[0])
        name = _language(code)
        yield Asked(
            "language",
            _GO_ON.get(code, f"Could we go on in {name} for a moment?"),
            about=code,
            then_ask=None if code == "en" else f"How do you use {name} at work?",
            why=Line(need["evidence"], "Languages"),
        )
        return


def _language(code: str) -> str:
    return LANGUAGE_NAMES.get(code, code)  # type: ignore[call-overload]


def _practical(sides: BothSides) -> Iterator[Asked]:
    job, pay = sides.job, sides.found.salary
    yield Asked(
        "practical",
        "What would you like to earn?",
        about="salary",
        why=Line(pay["text"], "The pay") if pay else Line("It often comes up in the first talk."),
    )
    yield Asked(
        "practical",
        "When could you start?",
        about="start",
        why=Line("They plan the work around it."),
    )
    home = (sides.profile.city or "").casefold()
    if job.work_mode != "remote" and job.cities and home:
        if home not in {city.casefold() for city in job.cities}:
            yield Asked(
                "practical",
                f"Would you move to {job.cities[0]}, or travel there?",
                about="place",
                why=Line(f"The job is in {job.cities[0]}, and you live in {sides.profile.city}."),
            )
        elif job.work_mode == "hybrid":
            yield Asked(
                "practical",
                "How many days a week would you like to be at the office?",
                about="office",
                why=Line("The job is partly remote."),
            )


# What helps with an answer


def outline_of(asked: Asked, sides: BothSides) -> list[Point]:
    """What the profile and the ad have for an answer, and what only the person knows."""
    build = _OUTLINES.get(asked.topic)
    return list(build(asked, sides)) if build else []


def _for_opening(asked: Asked, sides: BothSides) -> Iterator[Point]:
    grounds = sides.grounds
    chooser = Chooser(grounds)
    work = [entry for entry in grounds.entries if entry.kind == "experience"]
    if now := min(work, key=lambda entry: (entry.ended, entry.began), default=None):
        ended = now.ended > 0.1
        yield Point(
            "profile",
            "What you did last" if ended else "What you do now",
            ", ".join(filter(None, [now.title, as_people_say(now.place)])),
            now.when,
        )
    if opens := chooser.closest_entry():
        for line in chooser.lines_about(opens):
            yield _told("What fits this job", Told(opens, line))
    yield from _own_stories(grounds, "path")
    yield from _own_reasons(grounds) or [
        Point(
            "you",
            "Why this job",
            f"One thing about {as_people_say(grounds.company)} that made you apply.",
        )
    ]


def _own_reasons(grounds: Grounds) -> list[Point]:
    """What they've said about this job for their letter."""
    return [Point("yours", "What you said for your letter", line.text) for line in grounds.own[:2]]


# What they told goes in whole, up to here.
MAX_STORY = 420


def _own_stories(grounds: Grounds, *topics: StoryTopic) -> list[Point]:
    """What they've told about themselves, the first of these topics that they've told about."""
    for topic in topics:
        if told := [story for story in grounds.stories if story.topic == topic]:
            return [_as_told(story) for story in told[:MOST_TOLD]]
    return []


def _as_told(story: Story) -> Point:
    text = " ".join(line.text for line in story.lines)
    if len(text) > MAX_STORY:
        text = text[: MAX_STORY - 1].rsplit(" ", 1)[0].rstrip(",;:.") + "\u2026"
    return Point("yours", f"In your own words, about {story.yours}", text)


def _for_motive(asked: Asked, sides: BothSides) -> Iterator[Point]:
    grounds = sides.grounds
    for line in [line for line in grounds.ad if line.where == THE_EMPLOYER][:2]:
        yield Point("ad", "What they say about themselves", line.text)
    if duty := next((line for line in grounds.ad if line.where == THE_WORK), None):
        yield Point("ad", "What you'd do there", duty.text)
    if reasons := [*_own_reasons(grounds), *_own_stories(grounds, "next", "enjoys")]:
        yield from reasons
        return
    yield Point(
        "you",
        "Your own reason",
        "What made you stop at this ad? One reason of your own says more than praise.",
    )


def _for_work(asked: Asked, sides: BothSides) -> Iterator[Point]:
    grounds = sides.grounds
    duty = asked.why.text if asked.why else asked.question
    if told := _alike(duty, grounds):
        yield from (_told("What you've done", each) for each in told)
        yield from _what_came_of(told)
        return
    chooser = Chooser(grounds)
    if opens := chooser.closest_entry():
        yield _told("The closest you have", Told(opens, chooser.lines_about(opens)[0]))
    yield Point("you", "How it carries over", "What's the same here? Say it in one sentence.")


def _alike(text: str, grounds: Grounds) -> list[Told]:
    """The lines of the profile that come closest to a line of the ad."""
    ideas = [mine for ad, mine in WORK if ad.search(text)]

    def shared(told: Told) -> float:
        same = sum(1 for idea in ideas if idea.search(told.line.text))
        return in_common(text, told.line) + ALIKE_ENOUGH * same

    near = [(shared(told), told) for told in _all_told(grounds)]
    near = [each for each in near if each[0] >= ALIKE_ENOUGH]
    near.sort(key=lambda each: -each[0] * worth_of(each[1].entry))
    return [told for _, told in near[:MOST_TOLD]]


def _all_told(grounds: Grounds) -> Iterator[Told]:
    for entry in grounds.entries:
        for line in entry.lines:
            if line.text != entry.title or len(entry.lines) == 1:
                yield Told(entry, line)


def _for_skill(asked: Asked, sides: BothSides) -> Iterator[Point]:
    name = catalog().skills[asked.about].name if asked.about in catalog().skills else asked.about
    if told := _with_skill(asked.about, sides.grounds):
        yield from (_told("Where you used it", each) for each in told)
        yield from _what_came_of(told)
        return
    yield Point(
        "you",
        "Where you used it",
        f"{name} is on your profile, but no job or project there shows it. Where was it?",
    )


def _with_skill(slug: str, grounds: Grounds) -> list[Told]:
    shown = [told for told in _all_told(grounds) if slug in skills_in(told.line.text)]
    shown.sort(key=lambda told: -(worth_of(told.entry) * (1 + result_in(told.line.text) / 2)))
    return shown[:MOST_TOLD]


def _what_came_of(told: Sequence[Told]) -> Iterator[Point]:
    if not any(result_in(each.line.text) for each in told):
        yield Point(
            "you",
            "What came of it",
            "Your profile doesn't say. A number helps, even a rough one.",
        )


def _for_gap(asked: Asked, sides: BothSides) -> Iterator[Point]:
    grounds = sides.grounds
    if asked.about == YEARS:
        yield Point("say", "What you can say", f"I have {_about(grounds.years)} of related work.")
        chooser = Chooser(grounds)
        if opens := chooser.closest_entry():
            yield _told("What makes up for it", Told(opens, chooser.lines_about(opens)[0]))
        yield Point("you", "How fast you learn", _LEARNED)
        return
    gap = next((gap for gap in _gaps_of(sides) if " or ".join(gap.names) == asked.about), None)
    slugs = [skill.slug for name in asked.about.split(" or ") if (skill := skill_named(name))]
    if gap is None:
        # They've added it to their profile since.
        for slug in slugs[:1]:
            yield from _for_skill(Asked("skill", asked.question, about=slug), sides)
        return
    yield Point("say", "What you can say", gap.said)
    near = [found[0] for slug in slugs if (found := nearest(slug, grounds.skills))]
    for told in [told for slug in near for told in _with_skill(slug, grounds)][:1]:
        yield _told("What comes closest", told)
    yield Point("you", "How you'd learn it", _LEARNED)


_LEARNED = "How did you learn the last thing that was new to you? That's your best proof."


# What someone tells when they're asked about this. A model may have put the question in other
# words, so the words alone don't say it.
_TOLD_THEN: Mapping[str, StoryTopic] = {"disagree": "conflict", "mistake": "mistake"}


def to_keep(asked: Asked, grounds: Grounds) -> StoryTopic | None:
    """What an answer could be kept as on their profile, when nothing like it is there."""
    topic = _TOLD_THEN.get(asked.about) or story_asked_for(asked.question)
    return None if any(story.topic == topic for story in grounds.stories) else topic


def _for_story(asked: Asked, sides: BothSides) -> Iterator[Point]:
    grounds = sides.grounds
    # What broke in production may well have been their own doing.
    topic = "mistake" if asked.about == "quality" else _TOLD_THEN.get(asked.about)
    told = _own_stories(grounds, topic) if topic else []
    if told := told or [*map(_as_told, that_answer(grounds.stories, asked.question))][:MOST_TOLD]:
        yield from told
        yield Point("you", "How it ended", "What came of it, and what you took from it.")
        return
    if story := STORIES.get(asked.about):
        lines = [
            told for told in _all_told(sides.grounds) if story.on_profiles.search(told.line.text)
        ]
        lines.sort(key=lambda told: -worth_of(told.entry) * (1 + result_in(told.line.text) / 2))
        yield from (_told("There may be a story in this", told) for told in lines[:1])
    yield Point("you", "What was going on", "Where was it, and what was at stake? Two sentences.")
    yield Point("you", "What you did", "Your own part, one step after another.")
    yield Point("you", "How it ended", "What came of it, and what you took from it.")


def _for_language(asked: Asked, sides: BothSides) -> Iterator[Point]:
    name, level = _language(asked.about), sides.person.languages.get(asked.about)
    if level is None:
        yield Point("you", "How far you are", f"{name} isn't on your profile. Are you learning it?")
        return
    if level == "native":
        yield Point("profile", "Your level", f"{name} is your native language")
        return
    yield Point("profile", "Your level", f"{name} at {level_name(level)}")
    yield Point(
        "you",
        "A first sentence",
        f"Say two sentences about yourself in {name}, aloud. Then the start comes by itself.",
    )


def _for_practical(asked: Asked, sides: BothSides) -> Iterator[Point]:
    job, pay = sides.job, sides.found.salary
    if asked.about == "salary":
        if pay:
            yield Point("ad", "What the ad says", pay["text"])
        yield Point("you", "Your figure", "Gross and per month, and the least you'd say yes to.")
    elif asked.about == "start":
        yield Point("you", "Your notice period", "Count it from the day you'd sign.")
    else:
        where = ", ".join(filter(None, [job.location_text, _mode(job.work_mode)]))
        yield Point("ad", "What the ad says", where)
        yield Point("you", "What works for you", "Days at the office, or when you could move.")


def _mode(mode: str | None) -> str:
    return {"hybrid": "partly remote", "on_site": "at the office", "remote": "remote"}.get(
        mode or "", ""
    )


def _for_own(asked: Asked, sides: BothSides) -> Iterator[Point]:
    """A question from the person, or one that another employer asked them."""
    if only_they_know(asked.question):
        return
    grounds, found = sides.grounds, dict[int, Told]()
    if stories := that_answer(grounds.stories, asked.question):
        yield from map(_as_told, stories[:MOST_TOLD])
        return
    for slug in sorted(skills_in(asked.question, grounds.about)):
        found |= {id(told.line): told for told in _with_skill(slug, grounds)}
    told = list(found.values())[:MOST_TOLD] or _alike(asked.question, grounds)
    yield from (_told("What you've done", each) for each in told)
    yield from _what_came_of(told) if told else [_AN_EXAMPLE]


_AN_EXAMPLE = Point(
    "you", "An example", "One thing that happened, what you did, and what came of it."
)


_OUTLINES: Mapping[str, Callable[[Asked, BothSides], Iterable[Point]]] = {
    "opening": _for_opening,
    "motive": _for_motive,
    "work": _for_work,
    "skill": _for_skill,
    "gap": _for_gap,
    "story": _for_story,
    "language": _for_language,
    "practical": _for_practical,
    "own": _for_own,
}


def _told(label: str, told: Told) -> Point:
    return Point("profile", label, shortened(told.line.text), where_of(told.entry))


def where_of(entry: Entry) -> str:
    """ "Data engineer, Kuura Retail, since March 2024" """
    kind = "a project of your own" if entry.kind == "project" else ""
    return ", ".join(filter(None, [entry.title, as_people_say(entry.place), kind, entry.when]))


# What kind of talk it is

Focus = Literal["first", "technical", "team", "final"]
_FOCUSED: tuple[tuple[Focus, re.Pattern[str]], ...] = (
    ("technical", _any(r"technical|coding|code|case|system design|pair|tekni|assignm|task|test")),
    ("team", _any(r"team|colleague|cultur|values|peer|tiimi|kolleg")),
    ("final", _any(r"final|last|director|ceo|cto|founder|management|viimei|johto|slut")),
    ("first", _any(r"first|intro|screen|recruit|hr\b|phone|call|short|initial|ensimm|första")),
)  # fmt: skip
# What such a talk is mostly about comes first.
_ORDER: Mapping[Focus | None, tuple[Topic, ...]] = {
    "first": ("opening", "motive", "practical", "language", "work", "gap", "skill", "story"),
    "technical": ("work", "skill", "gap", "opening", "story", "motive", "language", "practical"),
    "team": ("story", "opening", "motive", "work", "skill", "gap", "language", "practical"),
    "final": ("motive", "story", "work", "gap", "opening", "skill", "practical", "language"),
    None: ("opening", "motive", "work", "skill", "gap", "story", "language", "practical"),
}
# Nobody practises their notice period.
TO_PRACTISE: frozenset[Topic] = frozenset(
    {"opening", "motive", "work", "skill", "story", "gap", "own"}
)


def focus_of(interview: Interview | None) -> Focus | None:
    if interview is None:
        return None
    found = next((focus for focus, says in _FOCUSED if says.search(interview.name)), None)
    by_kind: dict[Kind, Focus] = {"task": "technical", "phone": "first"}
    return found or by_kind.get(interview.kind)  # type: ignore[arg-type]


def order_for(focus: Focus | None) -> tuple[Topic, ...]:
    """Their own questions come first in any talk: they know why they've added them."""
    return ("own", *_ORDER[focus], "for_them")

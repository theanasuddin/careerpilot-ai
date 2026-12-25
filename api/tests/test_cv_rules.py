"""A profile as a CV, what to put first for one ad, and what the page shows of a change."""

from dataclasses import replace
from datetime import date

import pytest

from landswell.cv.changes import Change, as_json, diff, from_json, key_of
from landswell.cv.document import Cv, compose
from landswell.cv.rules import gaps, listing, suggest, those_asked_for
from landswell.cv.skills import best_of
from landswell.letters.claims import check_line, lost, taken_up
from landswell.letters.sources import BothSides
from landswell.profile.store import ProfileParts
from tests.matching_helpers import TODAY, item
from tests.tailor_helpers import (
    BUSES,
    COURIERS,
    DEGREE,
    FEED,
    KUURA,
    LOIMU,
    MAP,
    NIGHTLY,
    PIPELINES,
    REPORTS,
    SEARCH,
    SKILLS,
    TESTS,
    change,
    in_finnish,
    mira,
    mira_parts,
    sides,
)


def cv_of(parts: ProfileParts, *changes: Change, marked: bool = False) -> Cv:
    return compose(mira(), parts, changes, marked=marked, today=TODAY)


def suggested(both: BothSides, *settled: Change) -> dict[str, Change]:
    found = suggest(both.found, both.person, both.profile, both.parts, settled)
    kinds = {each.kind: each for each in found}
    assert len(kinds) == len(found)
    return dict(kinds)


# The profile as a CV


def test_a_profile_becomes_a_cv() -> None:
    cv = cv_of(mira_parts())

    assert (cv.headline.text, cv.summary.text) == ("Data engineer", "")
    assert (cv.skills, cv.languages) == (SKILLS, ("Finnish (B1)", "English (C1)"))
    assert [(section.heading, len(section.entries)) for section in cv.sections] == [
        ("Work experience", 2),
        ("Projects", 1),
        ("Education", 1),
    ]
    now, before = cv.sections[0].entries
    assert (now.title, now.place, now.when) == (
        "Data engineer",
        "Kuura Retail, Tampere",
        "Mar 2024 \u2013 Present",
    )
    assert [line.text for line in now.lines] == [PIPELINES, REPORTS, NIGHTLY]
    assert before.when == "Jun 2021 \u2013 Feb 2024"
    assert [section.entries[0].when for section in cv.sections[1:]] == ["2023", "2019 \u2013 2021"]
    assert (cv.pages, cv.changes) == (1, [])


@pytest.mark.parametrize(
    ("worked_until", "studies_until", "first"),
    [
        ("2025-08", "2027", "Education"),
        # Two years of work say more than studies do.
        ("2026-10", "2027", "Work experience"),
        ("2025-08", "2024", "Work experience"),
    ],
)
def test_students_begin_with_their_studies(
    worked_until: str, studies_until: str, first: str
) -> None:
    job = item("experience", "Trainee", "2024-09", worked_until)
    degree = item("education", "BSc Computer Science", "2022", studies_until)
    assert cv_of(mira_parts(job, degree)).sections[0].heading == first


def test_a_long_cv_takes_more_pages() -> None:
    def jobs(count: int) -> ProfileParts:
        return mira_parts(
            *(
                item("experience", f"Job {n}", "2020", "2021", highlights=[SEARCH] * 5)
                for n in range(count)
            )
        )

    pages = [cv_of(jobs(count)).pages for count in (1, 6, 9, 12)]
    assert pages == sorted(pages) and pages[0] == 1 and 2 <= pages[-1] <= 2.5


# Changes in their places


def test_only_accepted_changes_are_on_the_final_cv() -> None:
    parts = mira_parts()
    changes = [
        change("headline", "Data engineer", "Data engineer, Airflow and dbt"),
        change("summary", (), "I build pipelines.", state="open"),
        change("line", NIGHTLY, "Built data quality checks in Python.", state="skipped"),
        change("line", REPORTS, (), by_hand=True),
        change("left_out", MAP.title, entry=key_of(MAP)),
    ]

    final = cv_of(parts, *changes)
    assert final.headline.text == "Data engineer, Airflow and dbt"
    assert final.summary.text == ""
    assert [line.text for line in final.sections[0].entries[0].lines] == [PIPELINES, NIGHTLY]
    assert [section.kind for section in final.sections] == ["experience", "education"]
    assert final.changes == []

    marked = cv_of(parts, *changes, marked=True)
    assert marked.summary.text == "I build pipelines."
    # The page shows what's gone too, so they can have it back.
    lines = marked.sections[0].entries[0].lines
    assert [line.text for line in lines] == [PIPELINES, "", NIGHTLY]
    assert marked.sections[1].entries[0].left_out == changes[-1].id
    order = [0, 1, 3, 2, 4]
    assert marked.changes == [changes[index].id for index in order]


def test_what_is_left_out_takes_its_suggestions_along() -> None:
    changes = [
        change("line", BUSES, "Shows where the buses are, with a REST API.", state="open"),
        change("points", (BUSES,), (BUSES,), entry=key_of(MAP), state="open"),
        change("left_out", MAP.title, entry=key_of(MAP)),
    ]
    marked = cv_of(mira_parts(), *changes, marked=True)
    # Nobody could see them on the page any more, or answer them.
    assert marked.changes == [changes[-1].id]


def test_what_someone_keeps_off_their_cv() -> None:
    parts = mira_parts(KUURA, MAP, FEED, DEGREE)

    def projects(*changes: Change, marked: bool = False) -> list[str]:
        cv = cv_of(parts, *changes, marked=marked)
        [section] = [section for section in cv.sections if section.kind == "project"]
        return [entry.title for entry in section.entries]

    assert projects() == projects(marked=True) == [MAP.title]
    page = cv_of(parts, marked=True)
    assert [(each.key, each.name) for each in page.not_on_it] == [(key_of(FEED), FEED.title)]
    assert cv_of(parts).not_on_it == ()

    # The CV for one job can have it all the same.
    wanted = change("put_on", FEED.title, entry=key_of(FEED), by_hand=True)
    assert projects(wanted) == [MAP.title, FEED.title]
    page = cv_of(parts, wanted, marked=True)
    assert (page.changes, page.not_on_it) == ([wanted.id], ())
    # A suggestion stands in its place, and it isn't on the finished CV.
    perhaps = replace(wanted, state="open")
    assert (projects(perhaps, marked=True), projects(perhaps)) == (
        [MAP.title, FEED.title],
        [MAP.title],
    )
    no = replace(wanted, state="skipped")
    assert projects(no, marked=True) == projects(no) == [MAP.title]
    # What they left out before they kept it off everywhere doesn't count any more.
    before = change("left_out", FEED.title, entry=key_of(FEED))
    assert projects(before, wanted) == [MAP.title, FEED.title]


def test_a_section_of_their_own_can_stay_off_too() -> None:
    sections = [
        {"heading": "Interests", "lines": ["Old radios"]},
        {"heading": "References", "lines": ["Anna Virtanen, Kuura Oy"], "on_cv": False},
    ]
    who, what = mira(own_sections=sections), mira_parts()
    assert [own.heading for own in compose(who, what).own_sections] == ["Interests"]
    page = compose(who, what, marked=True)
    assert [each.name for each in page.not_on_it] == ["References"]
    wanted = change("put_on", "References", entry=page.not_on_it[0].key)
    both = compose(who, what, [wanted], marked=True)
    assert [(own.heading, own.put_on) for own in both.own_sections] == [
        ("Interests", None),
        ("References", wanted.id),
    ]


def test_things_move_and_what_came_later_goes_last() -> None:
    other = item("project", "Sauna timer", "2024", None, highlights=["Runs on a Raspberry Pi."])
    parts = mira_parts(KUURA, MAP, other, skills=["React", "Python", "Go"])
    cv = cv_of(
        parts,
        change("skills", ("React", "Python"), ("Python", "Data pipelines", "React")),
        change("points", (PIPELINES, NIGHTLY), (NIGHTLY, PIPELINES), entry=key_of(KUURA)),
        change("projects", (MAP.title, other.title), (other.title, MAP.title)),
    )
    assert cv.skills == ("Python", "Data pipelines", "React", "Go")
    assert [line.text for line in cv.sections[0].entries[0].lines] == [NIGHTLY, PIPELINES, REPORTS]
    assert [entry.title for entry in cv.sections[1].entries] == [other.title, MAP.title]


def test_a_skill_that_left_the_profile_leaves_the_cv() -> None:
    parts = mira_parts(skills=["React"])
    reordered = change("skills", ("React", "Python"), ("Python", "Data pipelines", "React"))
    assert cv_of(parts, reordered).skills == ("Data pipelines", "React")


def test_a_change_for_a_line_that_is_gone_has_no_place() -> None:
    old = change("line", "Something they have since put another way.", "Used Kafka.", state="open")
    assert cv_of(mira_parts(), old, marked=True).changes == []


def test_changes_come_back_from_the_database_as_they_were() -> None:
    both = sides()
    [skills] = suggest(both.found, both.person, both.profile, both.parts)
    assert skills.ad and from_json(as_json(skills)) == skills


# What to put first


def test_skills_that_the_ad_names_come_first() -> None:
    skills = suggested(sides())["skills"]

    assert skills.before == SKILLS
    assert skills.after[:6] == ("Python", "SQL", "Data pipelines", "CI/CD", "Apache Airflow", "dbt")
    assert skills.after[6:] == ("Kotlin", "React", "TypeScript", "Power BI", "PostgreSQL", "Docker")
    assert skills.why == (
        "The ad names Python, SQL and Apache Airflow. New on the list: Data pipelines (comes with "
        "Apache Airflow) and CI/CD (comes with GitHub Actions at Loimu)."
    )
    assert [str(line) for line in skills.ad] == ["Must have: Strong Python and SQL"]


def test_a_cv_in_finnish_gets_no_english_words() -> None:
    changes = suggested(sides(of=in_finnish(), headline="Data-insinööri"))
    # It isn't told that Airflow makes "Data pipelines", and CI/CD is CI/CD in Finnish, too.
    assert changes["skills"].after[:4] == ("Python", "SQL", "CI/CD", "Apache Airflow")
    assert changes["skills"].why == (
        "The ad names Python, SQL and Apache Airflow. New on the list: CI/CD (comes with GitHub "
        "Actions)."
    )
    assert changes["points"].after[0].startswith("Ajan joka yö 40 putkea")


def test_skills_in_the_right_order_stay_as_they_are() -> None:
    both = sides(must=["Python", "SQL"], nice=[], of=mira_parts(skills=["SQL", "Python", "Go"]))
    assert suggest(both.found, both.person, both.profile, both.parts) == []


def test_which_skills_stay_when_someone_wants_only_a_few() -> None:
    cv = cv_of(mira_parts())
    assert best_of(cv, None) == best_of(cv, len(SKILLS)) == SKILLS
    # Nothing they did shows dbt or Docker.
    assert best_of(cv, 8) == tuple(name for name in SKILLS if name not in ("dbt", "Docker"))
    # One shows in two of their jobs and projects, and the catalog doesn't know the other.
    shop = item("project", "A page for Origami", "2024", "2024", highlights=["Built it in React."])
    more = replace(cv_of(mira_parts(KUURA, MAP, shop)), skills=("Linux", *SKILLS, "Origami"))
    assert best_of(more, 1) == ("React",)
    assert best_of(more, 6)[-1] == "Origami" and "Linux" not in best_of(more, 6)

    # What the ad asks for stays before all of that.
    found = sides().found
    asked = those_asked_for(found, SKILLS)
    assert asked == ("Python", "SQL", "Apache Airflow", "dbt")
    assert best_of(replace(cv, asked=asked), 4) == asked
    assert best_of(replace(cv, asked=asked), 1) == ("Python",)
    # GitHub Actions brings the CI/CD that it wants.
    names = ["Origami", "GitHub Actions", "Python", "Kotlin"]
    assert those_asked_for(found, names) == ("Python", "GitHub Actions")


def test_skills_in_their_own_words_answer_the_ad() -> None:
    names = ["Excel", "Java 17", "AWS (S3, EC2)", "Kotlin"]
    both = sides(must=["Strong in Java", "EC2 and S3"], nice=[], of=mira_parts(skills=names))
    assert those_asked_for(both.found, names) == ("Java 17", "AWS (S3, EC2)")
    skills = suggested(both)["skills"]
    assert skills.after == ("Java 17", "AWS (S3, EC2)", "Excel", "Kotlin")
    assert skills.why == "The ad names Java 17 and AWS (S3, EC2)."
    # AWS answers an ad that only has the names of its parts.
    assert those_asked_for(both.found, ["Kotlin", "AWS"]) == ("AWS",)


def test_the_point_that_answers_the_ad_goes_to_the_top() -> None:
    both = sides(must=["CI/CD with GitHub Actions"])
    points = suggested(both)["points"]
    assert (points.before, points.after) == (
        (COURIERS, SEARCH, TESTS),
        (TESTS, COURIERS, SEARCH),
    )
    assert points.entry == key_of(LOIMU)
    assert points.why == "This point shows GitHub Actions, which the ad asks for."


def test_the_project_that_fits_goes_first() -> None:
    model = item("project", "Bus delays", "2025", None, highlights=["Predicts them with PyTorch."])
    both = sides(must=["PyTorch"], of=mira_parts(KUURA, MAP, model))
    projects = suggested(both)["projects"]
    assert projects.after == (model.title, MAP.title)
    assert projects.why == "Bus delays shows PyTorch, which the ad asks for."


def test_a_long_cv_can_do_without_what_says_nothing_about_the_job() -> None:
    jobs = [
        item("experience", f"Developer {n}", "2020", "2021", highlights=[SEARCH] * 5)
        for n in range(11)
    ]
    talks = [
        item("volunteering", f"Choir {n}", "2020", "2021", highlights=["Sang the second alto."])
        for n in range(6)
    ]
    both = sides(of=mira_parts(*jobs, MAP, DEGREE, *talks))
    out = [
        each
        for each in suggest(both.found, both.person, both.profile, both.parts)
        if each.kind == "left_out"
    ]
    assert out and {each.before[0] for each in out} <= {MAP.title, *(talk.title for talk in talks)}
    assert out[0].before == ("Choir 5",)
    assert out[0].why == "It has nothing this ad asks for, and your CV runs to 2.5 pages."
    # On fewer pages, every line has to say something. With enough of them, all can stay.
    for pages, expected in ((1, "your CV is long for one page."), (3, None)):
        found = suggest(both.found, both.person, both.profile, both.parts, pages=pages)
        assert next((each.why for each in found if each.kind == "left_out"), None) == (
            expected and f"It has nothing this ad asks for, and {expected}"
        )
    # Someone who has cut it already isn't asked again.
    settled = [change("left_out", talk.title, entry=key_of(talk)) for talk in talks]
    again = suggest(both.found, both.person, both.profile, both.parts, settled)
    assert not {each.entry for each in again} & {each.entry for each in settled}


def test_what_only_shows_off_their_cv_can_go_on_this_one() -> None:
    both = sides(of=mira_parts(KUURA, MAP, FEED, DEGREE))
    found = suggested(both)["put_on"]
    assert (found.before, found.entry) == ((FEED.title,), key_of(FEED))
    assert found.why == "Only this one shows Apache Kafka and SQL, which the ad asks for."
    assert "Kafka or another tool for streaming" in [line.text for line in found.ad]
    # Once it's settled, that's that.
    for state in ("accepted", "skipped"):
        assert "put_on" not in suggested(both, replace(found, state=state))
    # Something on the CV shows it already, or the ad doesn't insist on it.
    reads = ["Reads it from Kafka into PostgreSQL."]
    streams = item("project", "Bus feed", "2024", "2024", highlights=reads)
    assert "put_on" not in suggested(sides(of=mira_parts(KUURA, streams, FEED, DEGREE)))
    assert "put_on" not in suggested(sides(must=["Docker"], nice=["Kafka"], of=both.parts))


def test_what_is_settled_is_not_suggested_again() -> None:
    skipped = change("skills", SKILLS, SKILLS, state="skipped")
    assert suggested(sides(), skipped) == {}


def test_an_ad_that_names_no_skills_suggests_nothing() -> None:
    both = sides(must=["A curious mind"], nice=[])
    both.found.mentioned_skills = []
    assert suggest(both.found, both.person, both.profile, both.parts) == []


def test_what_the_profile_does_not_show() -> None:
    must = [
        "Python and Snowflake",
        "Kafka or RabbitMQ",
        "Airflow or Dagster",
        "Data engineering",
        "Data platforms (AWS, Azure)",
        "Databases (MongoDB, PostgreSQL)",
        "Snowflake or Databricks",
        "Machine learning or statistics",
    ]
    both = sides(must=must)
    assert gaps(both.found, both.person) == [
        "Snowflake",
        "Apache Kafka or RabbitMQ",
        "Data platforms",
        "AWS or Azure",
        # The third says nothing that the first doesn't.
        "Machine learning or statistics",
    ]


def test_what_is_missing_once_each() -> None:
    must = ["AWS (EC2, S3, RDS)", "Jest or Vitest", "Message queues such as RabbitMQ or SQS"]
    both = sides(must=must)
    assert gaps(both.found, both.person) == ["AWS", "Jest or Vitest", "Message queues"]
    # Cypress and Playwright differ, and Mocha is as good as Jest.
    both = sides(must=["Jest", "Cypress"], of=mira_parts(skills=["Mocha", "Playwright"]))
    assert gaps(both.found, both.person) == ["Cypress"]


def test_lists_in_a_sentence() -> None:
    assert [listing(names) for names in ([], ["Go"], ["Go", "Rust"], ["Go", "Rust", "C"])] == [
        "",
        "Go",
        "Go and Rust",
        "Go, Rust and C",
    ]


# A line of the CV in other words


@pytest.mark.parametrize(
    ("text", "wrong", "unsure"),
    [
        ("Built a check in Python that stops a pipeline with wrong numbers.", [], []),
        (
            "Built data quality checks in Python that stop a pipeline.",
            [],
            ["Your profile doesn't say \u201cdata quality\u201d. Is that what this was?"],
        ),
        (
            "Ran 40 nightly Airflow and Kafka pipelines.",
            ["Your profile doesn't mention Apache Kafka."],
            [],
        ),
        (
            "Ran 40 nightly Airflow pipelines on PostgreSQL.",
            [],
            ["Your profile lists PostgreSQL, but not here. Did you use it here too?"],
        ),
        (
            "Ran 40 nightly Airflow pipelines behind REST APIs.",
            [],
            ["Your profile has \u201cREST APIs\u201d elsewhere. Is that what this was too?"],
        ),
        (
            "Ran 60 nightly Airflow pipelines for the sales reports.",
            ["This part of your profile doesn't mention 60."],
            [],
        ),
        (
            "Ran 40 nightly Airflow pipelines for Zalando.",
            ["This part of your profile doesn't mention Zalando."],
            [],
        ),
        (
            "Ran 40 nightly Airflow pipelines and led the team.",
            ["Your profile doesn't say you led or managed this (\u201cled\u201d)."],
            [],
        ),
    ],
)
def test_a_line_is_held_to_its_own_entry(text: str, wrong: list[str], unsure: list[str]) -> None:
    grounds = sides().grounds
    checked = check_line(text, grounds.entries[0], grounds)
    assert (list(checked.wrong), list(checked.unsure)) == (wrong, unsure)


def test_a_word_for_the_kind_of_work_is_for_the_person_to_confirm() -> None:
    both = sides(of=mira_parts(KUURA, MAP, skills=["Python"]))
    checked = check_line(
        "Built a CI/CD check in Python that stops a pipeline.",
        both.grounds.entries[0],
        both.grounds,
    )
    assert checked.wrong == ()
    assert checked.unsure == ("Your profile doesn't say \u201cCI/CD\u201d. Is that what this was?",)


def test_what_a_new_wording_loses() -> None:
    assert lost(SEARCH, "Made the order search faster with an index.") == [
        "900",
        "200",
        "PostgreSQL",
    ]
    assert lost(SEARCH, "Cut the order search from 900 ms to 200 ms in Postgres.") == []
    assert lost("Moved 12,000 rows and 3 tables.", "Moved 12k rows and three tables.") == []


def test_words_that_come_from_the_ad() -> None:
    ad = sides().grounds.ad
    new = "Built a check in Python with finance that stops a pipeline when the numbers look wrong."
    assert taken_up(NIGHTLY, new, ad) == ["finance"]
    assert taken_up(BUSES, BUSES, ad) == []


# Before and after


@pytest.mark.parametrize(
    ("before", "after", "parts"),
    [
        (
            "Run 40 nightly Airflow pipelines that fill the sales reports.",
            "Run 40 nightly data pipelines in Airflow that fill the sales reports.",
            [
                ("same", "Run 40 nightly"),
                ("gone", "Airflow pipelines"),
                ("new", "data pipelines in Airflow"),
                ("same", "that fill the sales reports."),
            ],
        ),
        # A comma more isn't a change worth marking.
        (
            "Data engineer",
            "Data engineer, Airflow",
            [("same", "Data engineer,"), ("new", "Airflow")],
        ),
        (
            "Backend developer",
            "Data engineer, Airflow and dbt",
            [("gone", "Backend developer"), ("new", "Data engineer, Airflow and dbt")],
        ),
        ("", "I build pipelines.", [("new", "I build pipelines.")]),
        ("I build pipelines.", "", [("gone", "I build pipelines.")]),
    ],
)
def test_before_and_after_in_one(before: str, after: str, parts: list[tuple[str, str]]) -> None:
    assert [(part.kind, part.text) for part in diff(before, after)] == parts


def test_the_same_entry_has_the_same_key() -> None:
    assert key_of(KUURA) == key_of(
        item("experience", "Data Engineer", "2024-03", "2026-12", organization="Kuura Retail")
    )
    assert len({key_of(entry) for entry in (KUURA, LOIMU, MAP, DEGREE)}) == 4
    assert date(2026, 12, 22) == TODAY

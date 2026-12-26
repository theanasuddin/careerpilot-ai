"""What the two checks find in a letter, and what they leave alone."""

from dataclasses import replace

import pytest

from landswell.letters.claims import Entry, check_claims
from landswell.letters.review import RestsOn, advice_on, review
from landswell.letters.sides import (
    Side,
    only_about_them,
    parts_of,
    said_to_them,
    speaks_as_them,
    speaks_past_them,
)
from landswell.letters.style import habits_in, same_starts
from landswell.letters.text import (
    contracted,
    halved,
    in_good_english,
    lines_of,
    names_of,
    sentences_of,
    words_in,
)
from landswell.llm.grounding import Line, skills_in
from tests.letter_helpers import AD, KUURA, LOIMU, PROFILE, grounds

LETTER = """\
Dear hiring team,

At Kuura Retail I run forty Airflow pipelines every night, and they fill the reports that the \
sales team reads in the morning. When a number looks wrong, a check I wrote in Python stops the \
pipeline before anyone sees it.

What drew me to Tulva is the line about agreeing with finance on what each number means. I \
haven't used Kafka at work, but I'd like to learn it on your payment events.

I live in Tampere and could come any day. The check is easy to show, and so are the reports.

Kind regards,
Mira Lind
"""


# Lines and sentences


def test_a_letter_comes_apart_into_its_lines() -> None:
    lines = lines_of(LETTER)
    assert [line.kind for line in lines] == ["greeting", *["text"] * 3, *["closing"] * 2]
    assert [len(line.sentences) for line in lines] == [1, 2, 2, 2, 1, 1]
    assert [line.gap for line in lines] == [False, True, True, True, True, False]


def test_a_text_without_greeting_or_closing_is_all_text() -> None:
    lines = lines_of("Thank you for asking.\nI build data pipelines.")
    assert [(line.kind, line.gap) for line in lines] == [("text", False), ("text", False)]
    assert lines_of(" \n\n") == []


@pytest.mark.parametrize(
    ("greeting", "closing"),
    [
        ("Hei Tulvan väki,", "Ystävällisin terveisin,"),
        ("Hej Tulva,", "Med vänliga hälsningar,"),
        ("Sehr geehrte Frau Berg,", "Mit freundlichen Grüßen"),
        ("Liebes Tulva-Team,", "Viele Grüße,"),
    ],
)
def test_greetings_in_other_languages(greeting: str, closing: str) -> None:
    lines = lines_of(f"{greeting}\n\nI build data pipelines.\n\n{closing}\nMira Lind")
    assert [line.kind for line in lines] == ["greeting", "text", "closing", "closing"]


@pytest.mark.parametrize(
    ("line", "count"),
    [
        ("I used tools such as dbt, i.e. SQL with tests. It worked.", 2),
        ("It took 1.5 s, e.g. for one order. Then 0.2 s.", 2),
        ("Does it scale? Yes! It does.", 3),
        ("I work with Node.js and .NET at J. Berg Oy. Every day.", 2),
        ("A crowded room doesn't. I've taught before.", 2),
        ("It took 300 ms. Ms. Lind said it was No. 1.", 2),
        ("No full stop here", 1),
    ],
)
def test_sentences_end_where_they_should(line: str, count: int) -> None:
    found = sentences_of(line)
    assert len(found) == count and " ".join(found) == line


@pytest.mark.parametrize(
    ("written", "said"),
    [
        ("I have not used Kafka yet.", "I haven't used Kafka yet."),
        ("I have built it, and I have an MSc.", "I've built it, and I have an MSc."),
        ("I am sure you are building one.", "I'm sure you're building one."),
        ("That is as good as I am.", "That's as good as I am."),
        ("It is not done, and it cannot wait.", "It isn't done, and it can't wait."),
        ("I know how hard it is to use it.", "I know how hard it is to use it."),
        ("You are where I am now.", "You're where I am now."),
    ],
)
def test_letters_have_contractions(written: str, said: str) -> None:
    assert contracted(written) == said


@pytest.mark.parametrize(
    ("sentence", "halves"),
    [
        (
            "I want this job because I cut the search with an index, and I'd like to do that here.",
            [
                "I want this job because I cut the search with an index.",
                "I'd like to do that here.",
            ],
        ),
        (
            "I haven't used Kafka or Terraform at work yet, but I'd like to learn both of them.",
            [
                "I haven't used Kafka or Terraform at work yet.",
                "But I'd like to learn both of them.",
            ],
        ),
        # Nothing begins here that could stand on its own.
        ("I run the pipelines, the reports and the checks for finance and for sales.", None),
        ("I run them, and it works.", None),
    ],
)
def test_a_long_sentence_becomes_two(sentence: str, halves: list[str] | None) -> None:
    assert halved(sentence, 12) == (halves or [sentence])
    assert halved(sentence, 40) == [sentence]


def test_counting_words() -> None:
    assert words_in("I've cut it from 900 ms to 200 ms, in C++ and Node.js.") == 13


def test_what_a_letter_calls_a_company() -> None:
    assert names_of("Tulva Payments Oy") == ["Tulva Payments Oy", "Tulva Payments", "Tulva"]
    assert names_of("Acme, Inc.") == ["Acme, Inc.", "Acme"]
    assert names_of("Oy Kuura Ab") == ["Oy Kuura Ab", "Kuura"]
    assert names_of("Kuura Retail Oy Ab") == ["Kuura Retail Oy Ab", "Kuura Retail", "Kuura"]
    # Nobody would think of the company.
    assert names_of("Nordic Solutions Oy") == ["Nordic Solutions Oy", "Nordic Solutions"]
    assert names_of(" ") == []


# Whose thought it is


@pytest.mark.parametrize(
    ("sentence", "parts"),
    [
        (
            "At Kuura I ran forty reports on Airflow, which your data team uses too.",
            "person: At Kuura I ran forty reports on Airflow / "
            "employer: which your data team uses too.",
        ),
        (
            "Your ad asks for Kafka, and I ran it for two years at Loimu.",
            "employer: Your ad asks for Kafka / person: and I ran it for two years at Loimu.",
        ),
        (
            "Because you work with banks, I'd expect the checks I wrote to matter.",
            "employer: Because you work with banks / wish: I'd expect the checks / "
            "person: I wrote / wish: to matter.",
        ),
        ("I'd like to do the same for you.", "wish: I'd like to do the same for you."),
        (
            "What I'd bring is five years of Python and a habit of writing tests.",
            "person: What I'd bring is five years of Python and a habit of writing tests.",
        ),
        (
            "I'm looking for a team where I can use Kafka.",
            "wish: I'm looking for a team / wish: where I can use Kafka.",
        ),
        (
            "Tulva runs card payments, so a wrong number there costs money.",
            "employer: Tulva runs card payments, so a wrong number there costs money.",
        ),
        ("The checks stop a pipeline.", "nobody: The checks stop a pipeline."),
        (
            "I'd like to use my Python to help your analysts.",
            "wish: I'd like to use / person: my Python / wish: to help / employer: your analysts.",
        ),
        (
            "I'd like to connect the banks' own systems to ours, from cards to loans.",
            "wish: I'd like to connect the banks' own systems to ours, from cards to loans.",
        ),
        (
            "The part of this job I like most is that I can use my Python to help banks.",
            "employer: The part of this job / wish: I like most is / wish: that I can use / "
            "person: my Python / wish: to help banks.",
        ),
        (
            "The part I want is writing about payments, because I wrote for banks.",
            "wish: The part I want is writing about payments / person: because I wrote for banks.",
        ),
    ],
)
def test_a_sentence_comes_apart_into_sides(sentence: str, parts: str) -> None:
    found = parts_of(sentence, "Tulva Payments Oy")
    sides = ["wish" if part.wish else part.side or "nobody" for part in found]
    said = [f"{side}: {part.text}" for side, part in zip(sides, found, strict=True)]
    assert " / ".join(said) == parts


# Claims


@pytest.mark.parametrize(
    "sentence",
    [
        "At Kuura I run forty Airflow pipelines every night, and they fill the sales reports.",
        "When a number looks wrong, a check I wrote in Python stops the pipeline.",
        "You want someone to own the data platform on AWS and agree with finance what it means.",
        "At Loimu I built REST APIs in Kotlin, and an index took a search from 900 ms to 200 ms.",
        "I haven't used Kafka or Terraform, but I'd like to learn them on your payment events.",
        "I haven't designed streaming pipelines yet.",
        "I haven't worked with Snowflake yet, only with PostgreSQL.",
        "I've only used PostgreSQL, so Snowflake is new to me.",
        "I have five years of related work behind me, almost three of them at Kuura Retail.",
        "My Finnish is at B1, and I use English every day.",
        "Your pipelines run on dbt and Airflow, which I use too.",
        "Tulva runs card payments in 16 countries, so a wrong number there costs someone money.",
        "In my free time I made a map that shows where the buses of Tampere are.",
        "I have a master's degree in computer science from Tampere University.",
        "I could come to Espoo any day.",
        "My English is fluent and my Finnish isn't there yet.",
        "I'm not fluent in Finnish, but my English is proficient.",
        "I live in Tampere, which should help with your customers in Finland.",
        "Payment events are the kind of data I like.",
        "The pipelines run every night, on Wednesdays too, and one in two fills a report.",
        "I was a backend developer for two and a half years before that.",
        "At Kuura Retail I shouldn't have to look at every number.",
        "At Kuura I look after package management in Docker images.",
        "The part of this job I want is the streaming of payment events with Kafka.",
        "At Loimu I made the order search faster with an index.",
        "At Loimu an index took the order search from nine hundred milliseconds to two hundred.",
        "At Loimu an index made the order search four times faster.",
        "The order search at Loimu is nearly 5x faster since I put an index in.",
        "Tulva runs card payments in sixteen countries.",
        "The definition of each number is something I'd like to agree on with finance.",
        "I wrote a check in Python, so a pipeline stops when its numbers look wrong.",
        "I put an index in, so the order search went from 900 ms to 200 ms.",
        "I moved the reports to Power BI, so I know both sides of them.",
        "My Finnish is at B1, so a meeting with your customers is still hard work.",
        "I haven't used Kafka, so the payment events would be the new part.",
        "I know what a double booking costs a courier.",
        "Since March 2024 I've run the pipelines at Kuura Retail.",
        "I built REST APIs at Loimu from June 2021 to February 2024.",
        # What they'd ask, and what they like, claims nothing.
        "My first question would be which of the payment events comes in late.",
        "Owning the data platform sounds right to me.",
        "I like that each number has to mean the same to a bank and to you.",
        # An index does it alone, and the largest number isn't the largest company.
        "At Loimu an index alone took the order search from 900 ms to 200 ms.",
        "You want the largest number to mean the same to everyone.",
        "My Finnish is good enough for a workshop with your customers.",
        "I learned to build pages in React for my map of the buses.",
        "Snowflake would be new to my pipelines.",
    ],
)
def test_true_sentences_pass(sentence: str) -> None:
    assert check_claims(sentence, grounds()).doubts == ()


@pytest.mark.parametrize(
    ("before", "sentence", "doubted"),
    [
        ("employer", "A courier has the same problem.", False),
        ("employer", "The buses of Tampere have it too.", False),
        ("person", "Banks are a harder audience than couriers.", False),
        # That's one more thing they've done, or one more thing you do.
        ("person", "The payment events came next.", True),
        ("employer", "Its sauna has the same problem.", True),
    ],
)
def test_a_sentence_that_leads_over_is_about_both(
    before: Side, sentence: str, doubted: bool
) -> None:
    assert bool(check_claims(sentence, grounds(), before).doubts) is doubted


@pytest.mark.parametrize(
    ("sentence", "doubts"),
    [
        ("You have the same problem, with card payments in place of couriers.", ()),
        ("Your team counts payment events instead of my couriers' orders.", ()),
        # Only what comes after it can be the person's, and it has to be on their profile.
        (
            "You have the same problem, with saunas in place of couriers.",
            ("The ad doesn't mention saunas.",),
        ),
        (
            "You have the same problem, with trams in place of saunas.",
            ("The ad doesn't mention trams or saunas.",),
        ),
    ],
)
def test_what_they_have_in_place_of_what_you_know(sentence: str, doubts: tuple[str, ...]) -> None:
    assert check_claims(sentence, grounds()).doubts == doubts


@pytest.mark.parametrize(
    "sentence",
    [
        "There you learn to ask first.",
        "At Kuura you learn to read the numbers first.",
        "When you run forty pipelines, you learn which number to check first.",
        "In finance you never know which report nobody reads.",
        "You get used to numbers that look wrong.",
        "It teaches you to check the reports first.",
    ],
)
def test_what_holds_for_anyone_is_no_claim_about_the_reader(sentence: str) -> None:
    assert [part.general for part in parts_of(sentence, "Tulva Payments Oy")] == [True]
    assert check_claims(sentence, grounds(), "person").doubts == ()


@pytest.mark.parametrize(
    "sentence",
    ["You learn from forty harbours.", "Your team learns to ask first.", "You need forty nurses."],
)
def test_but_the_reader_is_still_you(sentence: str) -> None:
    assert [part.side for part in parts_of(sentence)] == ["employer"]


def test_a_name_in_small_letters_is_one_finding() -> None:
    said = "At Kuura I set up azure synapse link and unity catalog."
    [doubt] = check_claims(said, grounds()).doubts
    assert doubt == "Your profile doesn't mention azure synapse link or unity catalog."


def test_what_nobody_mentions_is_named_the_way_its_written() -> None:
    [doubt] = check_claims("Your office in Tampere has a sauna.", grounds()).doubts
    assert doubt == "The ad doesn't mention Tampere or sauna."
    [doubt] = check_claims("At Kuura I run twelve clusters.", grounds()).doubts
    assert doubt == "Your profile doesn't mention twelve clusters."
    # Two words with a capital next to each other are one name.
    [doubt] = check_claims("At Kuura I use Sauna Desk and Rovaniemi.", grounds()).doubts
    assert doubt == "Neither the ad nor your profile mentions Sauna Desk or Rovaniemi."


def test_tests_on_every_pull_request_are_automated_tests() -> None:
    sentence = "I wrote automated tests and the GitHub Actions workflows that run them."
    line = Line("Set up GitHub Actions, which runs the tests on every pull request.", KUURA)
    known = grounds()
    tested = replace(
        known, whole_profile=(*PROFILE, line), skills=known.skills | skills_in(str(line))
    )
    assert check_claims(sentence, tested).doubts == ()
    assert "Test automation" in " ".join(check_claims(sentence, known).doubts)


@pytest.mark.parametrize(
    ("years", "says", "doubt"),
    [
        (2.4, "2.5 years", None),
        (2.4, "two and a half years", None),
        (2.4, "three years", "Your profile has about 2.5 years of related work."),
        (2.8, "three years", None),
        (1.4, "a year and a half", None),
        (0.5, "a year", None),
        (0.5, "two years", "Your profile has less than a year of related work."),
    ],
)
def test_years_count_up_to_the_next_half(years: float, says: str, doubt: str | None) -> None:
    known = replace(grounds(), years=years)
    checked = check_claims(f"I have {says} of related work behind me.", known)
    assert checked.doubts == ((doubt,) if doubt else ())


def test_the_years_of_something_else() -> None:
    line = Line("Cleaned ten years of sensor data for a map of where the ground freezes.", LOIMU)
    known = replace(grounds(), whole_profile=(*PROFILE, line))
    said = "At Loimu I also cleaned 10 years of sensor data."
    assert check_claims(said, known).doubts == ()
    [doubt] = check_claims("I've worked with data for ten years.", known).doubts
    assert doubt == "Your profile has about 5 years of related work."


def test_the_years_before_they_wrote_any_code() -> None:
    told = Line("Worked nights on the emergency ward of the hospital.")
    nurse = Entry("Nurse, Kemi", ("Kemi",), (told,), title="Nurse", place="Kemi", years=7.0)
    known = grounds()
    known = replace(
        known, entries=(*known.entries, nurse), whole_profile=(*PROFILE, told), years=5.0
    )
    said = "For seven years I worked nights on a ward in that hospital."
    assert check_claims(said, known).doubts == ()
    [doubt] = check_claims(said.replace("seven", "nine"), known).doubts
    assert doubt == "Your profile has about 7 years at Kemi."
    [doubt] = check_claims("I've written code for seven years.", known).doubts
    assert doubt == "Your profile has about 5 years of related work."


@pytest.mark.parametrize(
    ("sentence", "skills"),
    [
        ("At Kuura I deploy it with Helm on Kubernetes.", ("Helm", "Kubernetes")),
        ("I check the numbers in Python and Rust.", ("Rust",)),
        ("I run sixty nightly pipelines.", ()),
        ("I haven't used Kafka yet.", ()),
        ("You use Kubernetes for all of it.", ()),
    ],
)
def test_skills_that_could_go_on_the_profile(sentence: str, skills: tuple[str, ...]) -> None:
    assert set(check_claims(sentence, grounds()).skills) == set(skills)


def test_words_that_say_nothing_are_no_claim() -> None:
    """The style check has something to say about them already."""
    ad = (*AD, Line("A proven track record and a passion for clean data", "Must have"))
    asked = replace(grounds(), ad=ad, whole_ad=ad)
    sentence = "I'd bring a proven track record and a passion for this."
    assert check_claims(sentence, asked).doubts == () and habits_in(sentence)


@pytest.mark.parametrize(
    ("sentence", "doubt"),
    [
        (
            "I run streaming pipelines with Kafka.",
            "Your profile doesn't mention streaming or Apache Kafka.",
        ),
        ("I've worked with payments for years.", "Your profile doesn't mention payments."),
        ("I'd bring ten years of Python.", "Your profile has about 5 years of related work."),
        ("I spent six years at Loimu.", "Your profile has about 2.5 years at Loimu."),
        ("I have five and a half years behind me.", "Your profile has about 5 years of related"),
        ("I cut the order search by 80%.", "Your profile doesn't mention 80."),
        ("I run sixty nightly pipelines.", "Your profile doesn't mention sixty nightly pipelines."),
        ("At Loimu I ran the pipelines in Airflow.", "under Kuura Retail, not under Loimu."),
        ("I led a team of engineers.", "doesn't say you led or managed this (\u201cled\u201d)"),
        ("I mentored developers at Kuura Retail.", "taught or mentored anyone like this"),
        ("I built the reports from scratch.", "doesn't say this was yours alone"),
        ("My pipelines made the reports twice as fast.", "doesn't show this result"),
        ("The courier app I built serves thousands of people.", "doesn't give a number like this"),
        ("I made reports for a few hundred people.", "like this (\u201cfew hundred\u201d)"),
        ("I cut the search to three hundred milliseconds.", "mention three hundred milliseconds."),
        ("My Python certificate is new.", "doesn't mention this (\u201ccertificate\u201d)."),
        ("At Nokia I built dashboards.", "Neither the ad nor your profile mentions Nokia."),
        ("I haven't used Airflow yet.", "Your profile says you know Apache Airflow."),
        ("I haven't used Snowflake yet, only BigQuery.", "Your profile doesn't mention BigQuery"),
        ("You use Kubernetes for all of it.", "The ad doesn't mention Kubernetes."),
        ("Tulva serves 200 banks.", "The ad doesn't mention 200."),
        ("Tulva serves fifty banks.", "The ad doesn't mention fifty banks."),
        ("I'd like to see how sixty teams use it.", "nor your profile mentions sixty teams."),
        ("My index made the search ten times faster.", "result (\u201cten times faster\u201d)."),
        ("I cut the order search in half with an index.", "this result (\u201cin half\u201d)."),
        ("My work is at https://example.com/mira.", "It has a link or an address in it."),
        ("Rust would be a good start.", "Neither the ad nor your profile mentions Rust."),
        ("I'm ready to move to Espoo.", "Only you can promise this (\u201cready to move\u201d)."),
        ("Tampere is close, and I'm happy to commute.", "promise this (\u201ccommute\u201d)."),
        ("Moving the reports taught me patience.", "doesn't say what you got out of this"),
        ("I work with Docker every day.", "how often you do this (\u201cevery day\u201d)."),
        ("At Kuura I look after team management.", "doesn't say you led or managed this"),
        ("Last year I moved the reports to Power BI.", "say this was \u201cLast year\u201d."),
        ("I check the numbers in Python with AI techniques.", "Your profile doesn't mention AI."),
        ("My Finnish is fluent as well.", "Your profile has Finnish at B1."),
        ("I speak English and Finnish at C1.", "Your profile has Finnish at B1."),
        ("English is my first language.", "Your profile has English at C1."),
        ("I have a PhD in computer science.", "Your profile doesn't have a doctorate."),
        ("I was a backend developer for five years.", "about 2.5 years as a backend developer."),
        ("The sales team opens my reports every Monday.", "say this was \u201cevery Monday\u201d."),
        ("We sold the courier app to three other companies.", "mention three other companies."),
        ("Two developers report to me.", "say you led or managed this (\u201creport to me\u201d)"),
        ("I could start in January.", "Only you can promise this (\u201ccould start in\u201d)."),
        ("I have the right to work in Finland.", "know this (\u201cright to work\u201d)."),
        ("I do it by keeping the API simple.", "say you work like this (\u201cby keeping\u201d)."),
        ("I always write the tests first.", "say you work like this (\u201cI always\u201d)."),
        ("I cut the order search to 200 ms, so nobody closes the app.",
         "say this came of it (\u201cso nobody closes the app\u201d)."),
        ("I built a check in Python so that the sales team can trust every report.",
         "say this came of it (\u201cso that the sales team can trust every report\u201d)."),
        ("I moved the reports to Power BI, which made the mornings calmer.",
         "say this came of it (\u201cwhich made the mornings calmer\u201d)."),
        ("Since March I've run 40 pipelines a night.",
         "Your profile says March 2024. Without the year it sounds like last March."),
        ("I left Loimu in February.", "says February 2024. Without the year"),
        ("In May I moved the reports to Power BI.", "Your profile doesn't say this was in May."),
    ],
)  # fmt: skip
def test_made_up_sentences_do_not(sentence: str, doubt: str) -> None:
    assert doubt in " ".join(check_claims(sentence, grounds()).doubts)


def test_a_result_in_a_sentence_of_its_own() -> None:
    letter = "I moved the reports from Excel to Power BI. That means the whole team sleeps well."
    [_, second] = review(letter, grounds()).sentences
    [doubt] = second.doubts
    assert "(\u201cThat means the whole team sleeps well\u201d)" in doubt
    letter = "I built a check in Python. It keeps a pipeline from running on wrong numbers."
    assert review(letter, grounds()).in_doubt == 0


@pytest.mark.parametrize(
    ("when", "began", "doubted"),
    [
        ("since August 2026", 0.3, False),
        ("since August 2025", 1.3, True),
        ("August 2025 to October 2026", 1.3, True),
        ("2025", 1.3, True),
    ],
)
def test_a_month_of_this_year_needs_no_year(when: str, began: float, doubted: bool) -> None:
    known = grounds()
    [now, *before] = known.entries
    known = replace(known, entries=(replace(now, when=when, began=began), *before))
    said = "Since August I've run the pipelines at Kuura Retail."
    assert bool(check_claims(said, known).doubts) == doubted


def test_what_the_person_promises_is_theirs_to_promise() -> None:
    sentence = "I'm ready to relocate to Espoo."
    assert check_claims(sentence, grounds()).doubts
    assert not check_claims(sentence, grounds("I'd relocate to Espoo for this one.")).doubts
    # The employer's own terms aren't a promise.
    assert not check_claims("You want someone willing to travel to Espoo.", grounds()).doubts


def test_a_result_has_to_be_about_the_same_work() -> None:
    assert not check_claims("I cut the order search to 200 ms.", grounds()).doubts
    assert check_claims("I cut the time our reports take.", grounds()).doubts


@pytest.mark.parametrize(
    ("line", "says", "holds"),
    [
        ("Cut the build from 40 minutes to 20.", "halved", True),
        ("Cut the build by 50%.", "halved", True),
        ("Made the build three times faster.", "tripled the speed of", True),
        ("Made the build three times faster.", "doubled the speed of", False),
        ("Cut the build from an hour to 10 minutes.", "halved", False),
    ],
)
def test_sums_come_out_right(line: str, says: str, holds: bool) -> None:
    known = replace(grounds(), whole_profile=(*PROFILE, Line(line, KUURA)))
    assert bool(check_claims(f"I {says} the build.", known).doubts) is not holds


def test_a_sentence_about_their_old_job_is_about_them() -> None:
    """Also without an "I", and after a sentence about the employer."""
    sentence = "At Loimu an index made the order search four times faster."
    assert check_claims(sentence, grounds(), "employer").doubts == ()
    [doubt] = check_claims("At Loimu it runs on Kafka.", grounds(), "employer").doubts
    assert doubt == "Your profile doesn't mention Apache Kafka."
    # When they've worked where they're applying, the ad may know it too.
    back = grounds(company="Loimu")
    assert check_claims("At Loimu it runs on Kafka.", back).doubts == ()


def test_two_people_dont_have_to_be_in_the_ad() -> None:
    """Nobody has counted them. Four countries are something else."""
    sentence = "You make sure that two people never get the same payment."
    assert "two people" not in " ".join(check_claims(sentence, grounds()).doubts)
    assert "four countries" in " ".join(check_claims("You're in four countries.", grounds()).doubts)


def test_teaching_nurses_is_teaching_people() -> None:
    line = Line("Trained six new nurses on the ward.", KUURA)
    taught = replace(grounds(), whole_profile=(*PROFILE, line))
    assert not check_claims("I trained six new colleagues.", taught).doubts
    assert check_claims("I trained six new colleagues.", grounds()).doubts


def test_what_you_say_about_a_job_counts_for_both_sides() -> None:
    sentence = "I led a hackathon team that built a payment app on Stripe."
    said = "At a hackathon I led the team that built a payment app on Stripe."
    assert check_claims(sentence, grounds()).doubts
    assert not check_claims(sentence, grounds(said)).doubts


def test_a_sentence_without_a_side_belongs_to_the_one_before() -> None:
    sentence = "That includes the payment events."
    assert check_claims(sentence, grounds(), "person").doubts
    assert not check_claims(sentence, grounds(), "employer").doubts
    assert not check_claims(sentence, grounds()).doubts


def test_a_letter_to_a_former_employer() -> None:
    sentence = "At Kuura Retail I moved the reports from Excel to Power BI."
    again = grounds()
    assert not check_claims(
        sentence, again.__class__(**{**vars(again), "company": "Kuura Retail"})
    ).doubts


# Style


@pytest.mark.parametrize(
    ("sentence", "what"),
    [
        ("I am writing to apply for the position.", "\u201cI am writing to\u201d"),
        ("I'm very excited about data.", "\u201cI'm very excited\u201d"),
        ("This is a great fit.", "\u201cgreat fit\u201d"),
        ("I have extensive experience in Python.", "\u201cextensive experience\u201d"),
        ("I excel at reports.", "\u201cexcel at\u201d"),
        ("I like your innovative team.", "\u201cinnovative team\u201d"),
        ("I'd make an immediate impact.", "\u201cimmediate impact\u201d"),
        ("I look forward to discussing the role.", "\u201clook forward to discussing\u201d"),
        ("I leveraged Airflow.", "\u201cleveraged\u201d"),
        ("I run pipelines \u2014 every night.", "the dash"),
        ("It works!", "the exclamation mark"),
        ("It isn't just a report.", "\u201cisn't just\u201d"),
        ("I moved the reports, ensuring they arrive.", "\u201censuring \u2026\u201d"),
        ("I wrote tests, checking the build and ensuring quality.", "\u201censuring \u2026\u201d"),
        ("I test it all, so the code is stable.", "\u201cso the code is stable \u2026\u201d"),
        ("I build scalable, reliable and fast apps.", "\u201cscalable, reliable and fast\u201d"),
        ("That matches your need for clean data.", "\u201cmatches your need\u201d"),
        ("My pipelines line up with Tulva's focus.", "\u201cline up with\u201d"),
        ("That work translates directly to payments.", "\u201ctranslates directly to\u201d"),
        ("I wrote the tests, keeping the code clean.", "\u201ckeeping \u2026\u201d"),
        ("Kafka isn't on my profile.", "\u201con my profile\u201d"),
        ("My pipelines match that goal.", "\u201cmatch that\u201d"),
        ("My work on Airflow is directly relevant.", "\u201crelevant\u201d"),
        ("You run reports, which is the same kind of work.", "\u201cthe same kind of work\u201d"),
        ("Clean data is exactly what you do.", "\u201cexactly what you do\u201d"),
        ("I run the pipelines (2024-03 onward).", "\u201c(2024-03 onward)\u201d"),
    ],
)  # fmt: skip
def test_habits_that_give_a_machine_away(sentence: str, what: str) -> None:
    assert [habit.what for habit in habits_in(sentence)] == [what]


def test_plain_sentences_are_left_alone() -> None:
    ad = [line.text for line in AD]
    for sentence in review(LETTER, grounds()).sentences:
        assert habits_in(sentence.text, ad=ad) == []
    assert habits_in("The numbers came from Excel at first.") == []
    # A product may be called what a machine likes to say.
    assert habits_in("At my last job I installed Robust on every server.") == []


def test_one_finding_for_one_phrase() -> None:
    [habit] = habits_in("That gave me robust experience.")
    assert habit.what == "\u201crobust experience\u201d"


def test_long_sentences() -> None:
    [habit] = habits_in("I built " + "a report and " * 11 + "a map.")
    assert habit.what is None and habit.say.startswith("37 words is long")


def test_sentences_that_repeat_the_ad() -> None:
    ad = [line.text for line in AD]
    [habit] = habits_in(
        "I work with finance and compliance to agree what each number means.", ad=ad
    )
    assert habit.what == f"\u201c{ad[4].replace('Work', 'work')}\u201d"
    # With other endings they're still the ad's.
    said = "I'd like to begin by working with finance and compliance to agree what a number means."
    [habit] = habits_in(said, ad=ad)
    assert habit.what == "\u201cworking with finance and compliance to agree what\u201d"
    # Lists of tools look the same everywhere.
    assert habits_in("I know a data platform on AWS, with Snowflake, dbt and Airflow.", ad=ad) == []
    # What the profile says in the same words is the person's own.
    own = ["Work with finance and compliance to agree on every number."]
    said = "I work with finance and compliance to agree what each number means."
    assert habits_in(said, ad=ad, own=own) == []


def test_three_sentences_in_a_row_that_begin_with_i() -> None:
    assert same_starts(["I run.", "I've built.", "I moved.", "I left."]) == {2}
    assert same_starts(["I run.", "It works.", "I moved.", "In March I left."]) == set()


# Both, over a whole letter


def test_a_good_letter_passes_both_checks() -> None:
    found = review(LETTER, grounds())
    assert (found.in_doubt, found.could_be_plainer, found.words) == (0, 0, 101)
    assert advice_on(found, letter=True) == []


def test_each_sentence_shows_what_it_rests_on() -> None:
    first, second, third, *_ = review(LETTER, grounds()).sentences
    assert first.rests_on.profile[0] == PROFILE[2]
    assert second.rests_on.profile == (PROFILE[4],)
    assert [line.where for line in third.rests_on.ad][:1] == ["The work"]


def test_the_lines_a_model_names_are_checked_too() -> None:
    sentence = "My reports are ready when people come to work."
    named = {sentence: RestsOn(profile=(PROFILE[3], PROFILE[7]))}
    [found] = review(sentence, grounds(), named=named).sentences
    # The other line is about something else.
    assert found.rests_on.profile == (PROFILE[3],)
    old = Line("Printed the reports.", KUURA)
    [found] = review(sentence, grounds(), named={sentence: RestsOn(profile=(old,))}).sentences
    assert old not in found.rests_on.profile


def test_a_letter_says_a_thing_once() -> None:
    text = (
        "At Kuura I run forty Airflow pipelines a night. A check I wrote in Python stops them.\n\n"
        "I run forty pipelines at Kuura. The map of the buses is a hobby."
    )
    first, second, third, fourth = review(text, grounds()).sentences
    assert [habit.say for habit in third.habits] == [
        "The letter says this already. Cut it, or tell something new."
    ]
    assert not (first.habits or second.habits or fourth.habits)
    # What they'd show is what it has told about.
    for more, marked in (("I could show you", False), ("At Kuura I wrote", True)):
        last = review(f"{text} {more} the check in Python.", grounds()).sentences[-1]
        assert bool(last.habits) is marked


@pytest.mark.parametrize(
    ("sentence", "flat"),
    [
        ("You build tools that let agents work with a database.", True),
        ("Your team runs the platform that couriers use to find their next address.", True),
        ("Tulva runs card payments in 16 countries.", True),
        ("At Tulva you work in small teams.", True),
        # These go on from what the person said.
        ("You plan shifts for nurses, and there a double booking costs more than a room.", False),
        ("Your shops get their numbers the same way, before the doors open.", False),
        ("Your engineers write their own tests, too.", False),
        ("You run payments, and I'd like to start with the late ones.", False),
        ("What do you do when two nurses want the same shift?", False),
    ],
)
def test_what_only_tells_them_about_themselves(sentence: str, flat: bool) -> None:
    assert only_about_them(sentence, "Tulva Payments Oy") is flat


@pytest.mark.parametrize(
    ("sentence", "name"),
    [
        ("Tulva runs card payments, and the numbers have to add up.", "Tulva"),
        ("At Tulva Payments, every number has to add up.", "Tulva Payments"),
        # These speak to them, or about both.
        ("You run card payments, and the numbers have to add up.", None),
        ("At Tulva you run card payments.", None),
        ("I've paid with a Tulva card for years.", None),
        ("Tulva is where I'd like to learn how payments work.", None),
        ("Card payments have to add up.", None),
    ],
)
def test_a_letter_says_you_to_its_reader(sentence: str, name: str | None) -> None:
    assert speaks_past_them(sentence, "Tulva Payments Oy") == name
    said = [str(habit) for each in review(sentence, grounds()).sentences for habit in each.habits]
    advice = f"\u201c{name}\u201d: You're writing to them, so say \u201cyou\u201d."
    assert (advice in said) is (name is not None)
    # Somebody else may read a form.
    in_a_form = review(sentence, grounds().with_question("Why Tulva?")).sentences
    assert not any("writing to them" in str(habit) for each in in_a_form for habit in each.habits)


@pytest.mark.parametrize(
    ("sentence", "ours"),
    [
        ("I'd like to start with connecting the harbours' own systems to ours.", "ours"),
        ("I'd be glad to meet the rest of our data team.", "our"),
        ("Our booking system runs in 140 harbours around the Baltic.", "Our"),
        # That's right for the reader, or it's about where they work now.
        ("I'd like to start with connecting the harbours' own systems to yours.", None),
        ("I'd like to know whether your Fridays are like ours.", None),
        ("I'd be glad to show you how we test our booking system.", None),
        ("We have our own booking system, and I look after it.", None),
        # Their own profile says it like this.
        ("I'd like to work on the first version of our app again.", None),
    ],
)
def test_ours_in_an_ad_is_yours_in_a_letter(sentence: str, ours: str | None) -> None:
    ad = [
        "Connect the harbours\u2019 own systems to ours, from payment terminals to boat lifts",
        "Our booking system runs in 140 harbours around the Baltic.",
        "You'll work with the rest of our data team on the first version of our app.",
    ]
    found = speaks_as_them(sentence, ad, ["Wrote the first version of our app."])
    assert (found and found[0]) == ours
    # What a model writes is put right without asking anyone.
    said = said_to_them(sentence, ad, ["Wrote the first version of our app."])
    theirs = {"ours": "to yours.", "our": " your data team.", "Our": "Your booking system"}
    assert (theirs[ours] in said and speaks_as_them(said, ad) is None) if ours else said == sentence


def test_a_letter_that_says_ours_gets_a_mark() -> None:
    known = grounds()
    ad = (*AD, Line("Connect the banks' own systems to ours", "The work"))
    said = "I'd like to start with connecting the banks' own systems to ours."
    [found] = review(said, replace(known, ad=ad, whole_ad=ad)).sentences
    assert found.doubts == ()
    assert [str(habit) for habit in found.habits] == [
        "\u201cours\u201d: That's how the ad says it. You're writing to them, so it's "
        "\u201cyours\u201d."
    ]


def test_a_paragraph_has_to_lead_somewhere() -> None:
    flat = "You run card payments for banks."
    mine = "At Kuura I run forty Airflow pipelines a night."
    said = "They know what they do. Say what it has to do with you, or cut it."

    def marked(text: str, question: str | None = None) -> list[str]:
        return [
            each.text
            for each in review(text, grounds().with_question(question)).sentences
            if said in [habit.say for habit in each.habits]
        ]

    assert marked(f"{mine} {flat}") == marked(f"{mine}\n\n{flat}") == [flat]
    # It may open a letter, and it may come before something of the person's own.
    assert marked(f"{flat} {mine}") == marked(f"{flat}\n\n{mine}") == []
    # "What do you know about us?" has it for an answer.
    assert marked(f"{mine} {flat}", "What do you know about us?") == []


def test_the_person_has_the_last_word() -> None:
    text = "I led a team of analysts, ensuring quality."
    found = review(text, grounds())
    assert (found.in_doubt, found.could_be_plainer) == (1, 1)
    settled = review(text, grounds(), vouched=[text], kept=[text])
    assert (settled.in_doubt, settled.could_be_plainer) == (0, 0)
    # What was found stays visible.
    assert settled.sentences[0].doubts == found.sentences[0].doubts


def test_typos() -> None:
    [typo] = [
        typo
        for sentence in review(LETTER.replace("morning", "mornign"), grounds()).sentences
        for typo in sentence.typos
    ]
    assert (typo.word, typo.meant) == ("mornign", ("morning",))
    # What it claims is looked up as it was meant.
    [sentence] = review("I've run our jobs on Kubernets.", grounds()).sentences
    assert sentence.doubts == ("Your profile doesn't mention Kubernetes.",)
    found = review("Every night I recieve numbers from sales.", grounds())
    assert (found.misspelt, found.in_doubt) == (1, 0)
    [settled] = review(found.sentences[0].text, grounds(), kept=[found.sentences[0].text]).sentences
    assert settled.typos and not settled.is_misspelt
    # The name of an employer is right, whatever it looks like.
    text = "At Kuura I run the pipelines, and I heard of {} from a friend."
    assert review(text.format("the Recieve"), grounds(company="Recieve Oy")).misspelt == 0
    # Each language has words that look like typos of English ones.
    assert review("Ich habe bei Kuura die Berichte gebaut und getestet.", grounds()).misspelt == 0


def test_a_letter_can_be_too_long() -> None:
    [advice] = advice_on(review("I run pipelines. " * 101, grounds()), letter=True)
    assert advice.startswith("It has 303 words.")


def test_a_letter_can_be_too_short() -> None:
    [advice] = advice_on(review("I run pipelines. I like yours.", grounds()), letter=True)
    assert advice.startswith("It has 6 words, so there's room for more.")
    assert advice_on(review("I run pipelines.", grounds()), letter=False) == []


def test_two_numbers_are_told_once() -> None:
    """The second time it's a repetition, even in a sentence about something else."""
    search = "At Loimu I cut the order search from 900 ms to 200 ms with a PostgreSQL index."
    show = "I could show you the plan of the query that went from 900 ms to 200 ms."
    first, second = review(f"{search}\n\n{show}", grounds()).sentences
    assert not first.habits
    assert "The letter has these numbers already" in str(second.habits[-1])
    # One of them may come again, and other numbers may come at any time.
    for fine in ("The 200 ms have held since then.", "I run 40 pipelines, and 2 people read them."):
        found = review(f"{search}\n\n{fine}", grounds()).sentences[1]
        assert not any("these numbers" in str(habit) for habit in found.habits)


# What models get wrong, and rules put right


@pytest.mark.parametrize(
    ("said", "right"),
    [
        ("I'd start with the links to the harbours own systems.",
         "I'd start with the links to the harbours' own systems."),
        ("Most of the harbours own a boat lift.", "Most of the harbours own a boat lift."),
        ("I like my own systems.", "I like my own systems."),
        ("Since August 2024 I built the booking service.",
         "Since August 2024 I've built the booking service."),
        ("Since 2023 I also ran the reports.", "Since 2023 I've also run the reports."),
        ("Since then I built two more.", "Since then I built two more."),
        ("In August 2024 I built the page.", "In August 2024 I built the page."),
    ],
)  # fmt: skip
def test_good_english(said: str, right: str) -> None:
    assert in_good_english(said) == right

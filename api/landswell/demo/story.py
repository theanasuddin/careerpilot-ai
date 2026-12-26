"""The story behind the demo: employers that don't exist, and how far Mira got with each.

There are only days in here, counted back from today, and stage.py makes dates of them. The
real jobs she has saved come from the database, because what we say about a real employer has
to be true.
"""

from dataclasses import dataclass
from datetime import time
from pathlib import Path

from landswell.applications.board import Outcome, Stage
from landswell.cv.changes import TextKind
from landswell.interviews.planned import Kind
from landswell.interviews.topics import Topic
from landswell.jobs.listing import Search
from landswell.typeset.ink import Ink

MADE_UP = "{company} doesn't exist. This ad was written for the Landswell demo."


@dataclass(frozen=True)
class Ad:
    title: str
    company: str
    location: str
    # {closes} is where the closing date goes.
    text: str
    # How many days ago it came up, how many are left, and how many it has been gone for.
    listed: int
    closes: int | None = None
    gone: int | None = None


@dataclass(frozen=True)
class Moved:
    days: int
    at: time
    stage: Stage
    outcome: Outcome | None = None
    by_agent: bool = False


@dataclass(frozen=True)
class Note:
    days: int
    at: time
    text: str


@dataclass(frozen=True)
class Written:
    """A letter, or an answer when there's a question. Mira has approved those she sent."""

    days: int
    at: time
    text: str
    question: str | None = None
    max_chars: int | None = None
    approved: bool = True


@dataclass(frozen=True)
class Wording:
    """Something on her CV in other words, for one job."""

    kind: TextKind
    text: str
    why: str
    # A few words from each line of the ad that it answers.
    answers: tuple[str, ...] = ()
    # How the line of her profile begins that it takes the place of.
    line: str | None = None


@dataclass(frozen=True)
class Talk:
    """An interview, in so many days, or so many days ago when that's less than nothing."""

    name: str
    days: int
    at: time
    minutes: int
    kind: Kind
    place: str | None = None
    people: tuple[str, ...] = ()
    notes: str | None = None


@dataclass(frozen=True)
class Try:
    """An answer she practised. `spoken` is the name of a recording of it, read by a machine."""

    days: int
    at: time
    text: str
    spoken: str | None = None


@dataclass(frozen=True)
class Rehearsed:
    """What she has done with a question."""

    topic: Topic
    # A few words of the question as our rules ask it, or all of it when it's one of her own.
    says: str
    notes: str = ""
    ready: bool = False
    # Whether they've asked her this.
    asked: bool = False
    tries: tuple[Try, ...] = ()


@dataclass(frozen=True)
class Progress:
    """How far she got with a job."""

    moves: tuple[Moved, ...]
    # Why the agent saved it.
    reason: str | None = None
    # What's next, and in how many days.
    next_step: tuple[str, int] | None = None
    notes: tuple[Note, ...] = ()
    talks: tuple[Talk, ...] = ()
    rehearsed: tuple[Rehearsed, ...] = ()
    texts: tuple[Written, ...] = ()
    wordings: tuple[Wording, ...] = ()
    # When she last looked at her CV for it.
    cv_on: tuple[int, time] | None = None
    # Whether she took the changes.
    cv_done: bool = False


@dataclass(frozen=True)
class Paper:
    """One of her documents, and when she added it. scripts/demo_papers.py makes the files."""

    name: str
    days: int
    at: time


@dataclass(frozen=True)
class Kept:
    """A search she keeps, and when she last looked at what's new in it."""

    name: str
    search: Search
    days: int
    at: time


HARBOURS = Ad(
    title="Backend Developer (Python)",
    company="Kaarnavene Labs",
    location="Tampere, Finland",
    listed=4,
    closes=5,
    text="""\
Kaarnavene Labs makes the booking system that guest harbours use. About 140 harbours around the \
Baltic run on it, and on a warm Friday in July all of them are busy at once. We're looking for a \
backend developer to join our team of five in Tampere.

What you'll do
- Build and look after the booking service, in Python with FastAPI and PostgreSQL
- Find out why something is slow and fix it before the season starts
- Connect the harbours' own systems to ours, from payment terminals to boat lifts
- Review your teammates' code, and have yours reviewed

What we're looking for
- At least two years of backend work in Python
- Good knowledge of SQL and PostgreSQL
- Experience with building REST APIs
- Docker and automated tests in your daily work
- Fluent English, the language we work in

Nice to have
- Experience with Redis
- Some React, for the days when a page needs a hand
- You've led a small team or a project

What we offer
- Hybrid work: two days a week at the office by Ratina, the rest where you like
- Time off in winter for everyone who worked in July
- A work boat. It's smaller than it sounds.

Apply by {closes}. Send us your CV, a cover letter and a work sample. One page about something \
you've built is plenty.
""",
)

WIND = Ad(
    title="Software Engineer, Data Platform",
    company="Tuulikello Energy",
    location="Helsinki, Finland",
    listed=9,
    text="""\
Tuulikello Energy tells wind farms how much power they'll make tomorrow. Grid operators in \
Finland and Sweden plan by our forecasts, so when the numbers are late, somebody calls. You'd \
join the four people who keep those numbers coming.

What you'll work on
- Services that take in weather data every ten minutes and check it
- The PostgreSQL database behind the forecasts, which grows by 40 million rows a month
- Ways to spot bad sensor readings before they end up in a forecast
- Whatever our two meteorologists need to try an idea

What we're looking for
- Good Python, and services that have run in production
- SQL, and a feeling for why a query is slow
- Docker and CI/CD
- Experience with data pipelines, in Airflow or something like it
- Good written and spoken English

It's a plus if you
- Have worked with time series or sensor data
- Know Kafka
- Have an opinion about the weather

What we offer
- Hybrid work from our office in Sörnäinen
- Four weeks of summer holiday that nobody calls you in
- A wind chime. Everyone gets one.
""",
)

BOGS = Ad(
    title="Backend Engineer",
    company="Suopursu Systems",
    location="Remote, Finland",
    listed=24,
    text="""\
Peat bogs hold a third of the world's soil carbon, and hardly anybody knows how they're doing. \
Suopursu Systems puts sensors in them. Researchers in nine countries use our data, and we're \
looking for a backend engineer to keep it flowing. Our office is in Oulu, and you can work from \
anywhere in Finland.

What you'll do
- Take in readings from 2,000 sensors that sit in a bog and have a weak signal
- Build an API that researchers can use without writing to us first
- Move our last two servers to the cloud

What we're looking for
- Experience with backend development in Java or Python
- PostgreSQL or another relational database
- REST APIs, from designing one to keeping it running
- You feel at home on a Linux command line
- Good English. The team of six speaks five languages at home.

Nice to have
- Spring Boot
- AWS
- Rubber boots, because you'll want to visit a bog
""",
)

VANS = Ad(
    title="Python Developer",
    company="Pikkulokki Logistics",
    location="Helsinki, Finland",
    listed=19,
    text="""\
Pikkulokki Logistics plans the routes of 300 parcel vans. When one of them is stuck behind a \
tram, our software moves its parcels to another van, and most people never notice.

What you'll do
- Develop our route planning services in Python and Django
- Make the map that dispatchers look at all day faster
- Look after what you build. Each of us is on call for one week in eight.

What we're looking for
- At least two years as a developer, mostly with Python
- Django, FastAPI or another web framework
- SQL and PostgreSQL
- Git and automated testing
- English is our working language. Finnish is a plus, for the days when a driver calls.

Nice to have
- PostGIS, or other work with maps
- React and TypeScript
- Kubernetes

What we offer
- Hybrid work, with Tuesdays and Thursdays at our office in Vallila
- 4,000 to 4,800 euros a month
""",
)

CLINICS = Ad(
    title="Full-stack Developer",
    company="Kelopuu Health",
    location="Tampere, Finland",
    listed=37,
    text="""\
220 small clinics run their day from our calendar. There are eleven of us at Kelopuu Health, and \
we're looking for a developer who likes to follow a feature from the database to the button.

What you'll do
- Build new features for the calendar, in Python and React
- Ask the people at the clinics what slows them down, and listen
- Keep patients' data safe in everything you do

What we're looking for
- Experience with React and TypeScript
- Backend development in Python or Node.js
- Experience with a database, preferably PostgreSQL
- At least one year in a job like this
- Professional English

Nice to have
- Finnish, because that's what most clinics write to us in
- Experience with health care systems
- Docker

What we offer
- Hybrid work from our office in Kaleva
- A salary of 4,000 to 4,600 euros a month
""",
)

READING = Ad(
    title="Software Developer",
    company="Mustikkapolku Learning",
    location="Jyväskylä, Finland",
    listed=34,
    gone=16,
    text="""\
Mustikkapolku Learning makes reading games for children between five and eight. They play them in \
900 schools, and they tell us at once when something is boring.

What you'll do
- Build games in TypeScript and React
- Build the tools that our teachers write new games with, in Python
- Sit in a classroom twice a year and watch what happens

What we're looking for
- Experience with TypeScript and React
- Backend development in Python or Java
- Fluent Finnish, spoken and written. Our games, our meetings and our players all speak it.

Nice to have
- You've made a game, however small
- Experience with accessibility
""",
)

TILLS = Ad(
    title="Junior Data Engineer",
    company="Hiillos Data",
    location="Helsinki, Finland",
    listed=55,
    gone=25,
    text="""\
Hiillos Data reads the tills of restaurants and hotels and turns them into a report that the \
owner looks at with the morning coffee. We're looking for our third data engineer.

What you'll do
- Build pipelines that bring in sales from forty kinds of tills
- Write the SQL behind the reports
- Find the missing receipt when a number looks wrong

What we're looking for
- Python and SQL
- The basics of data modelling
- Airflow, dbt or another tool like them
- English good enough to explain a number to a chef

Nice to have
- Power BI
- You've worked in a restaurant
""",
)


def _at(hour: int, minute: int) -> time:
    return time(hour, minute)


BOARD: dict[Ad, Progress] = {
    HARBOURS: Progress(
        moves=(Moved(2, _at(18, 5), "saved", by_agent=True),),
        reason=(
            "Python, FastAPI and PostgreSQL are all on your profile, and the ad says they work in "
            "English."
        ),
        texts=(
            Written(1, _at(19, 40), approved=False, text="""\
Dear Kaarnavene Labs team,

At Saunavuoro I built the booking service for shared saunas and laundry rooms, in Python and \
FastAPI with a PostgreSQL database. Yours does the same for guest harbours, and I'd like to work \
on it.

In July a slow page keeps a whole harbour waiting. Our search for free times used to take 2 s. \
With a better index it takes 300 ms. I've led a team of five developers. I also moved four \
services to Docker and set up tests that run on every pull request.

Some of your pages need React now and then. I wrote the page where residents change their own \
bookings in it, so I can help there too.

I'd like to hear what a warm Friday in July looks like from your side.

Best regards,
Mira Lind"""),
        ),
        cv_on=(1, _at(19, 55)),
        wordings=(
            Wording(
                "headline",
                "Backend developer in Python and PostgreSQL",
                why="It names Python and PostgreSQL, which the ad asks for.",
                answers=("two years of backend work", "Good knowledge of SQL"),
            ),
            Wording(
                "line",
                "Built the REST API of the booking service for shared saunas and laundry rooms in "
                "Python and FastAPI, with a PostgreSQL database.",
                why="It names REST APIs, which the ad asks for.",
                answers=("building REST APIs",),
                line="Built the booking service",
            ),
            Wording(
                "line",
                "Moved four services to Docker and set up automated tests that run on every pull "
                "request.",
                why="It says \u201cautomated\u201d, as the ad does.",
                answers=("Docker and automated tests",),
                line="Moved four services",
            ),
            Wording(
                "line",
                "Found out why the search for free times was slow, and cut it from 2 s to 300 ms "
                "with a better index in PostgreSQL.",
                why="It says \u201cslow\u201d, as the ad does.",
                answers=("Find out why something is slow",),
                line="Cut the search",
            ),
        ),
    ),
    WIND: Progress(
        moves=(Moved(7, _at(20, 15), "saved"), Moved(4, _at(18, 30), "applied")),
        notes=(
            Note(4, _at(18, 35), "Sent it through their form. They answer within two weeks."),
        ),
        texts=(
            Written(5, _at(20, 10), """\
Dear Tuulikello Energy team,

You want to catch bad sensor readings before they reach a forecast. I wrote my thesis on finding \
errors in sensor data with Python, and I'd like to do that where somebody waits for the numbers.

At Saunavuoro I built a booking service in Python and FastAPI with a PostgreSQL database. When \
the search for free times was slow, I cut it from 2 s to 300 ms with a better index. Your \
database grows by 40 million rows a month. I'm curious what gets slow first.

I haven't used Airflow yet. I have moved four services to Docker and set up tests that run on \
every pull request.

I'd be glad to talk about all of this, and about the weather.

Best regards,
Mira Lind"""),
            Written(4, _at(18, 10), question="Why do you want to work at Tuulikello Energy?",
                    max_chars=500, text="""\
A forecast is only as good as the readings behind it. I wrote my thesis on finding errors in \
sensor data with Python. Grid operators plan by your numbers, so somebody would notice when I \
find one. I'd also like to work next to two meteorologists, because I have questions."""),
            Written(4, _at(18, 20), question="What are your salary expectations (EUR per month)?",
                    text="Around 4,200. I'm happy to talk about it."),
        ),
        cv_on=(5, _at(20, 30)),
        cv_done=True,
        wordings=(
            Wording(
                "headline",
                "Backend developer in Python and SQL",
                why="It names Python and SQL, which the ad asks for.",
                answers=("Good Python", "SQL, and a feeling"),
            ),
            Wording(
                "line",
                "Moved four services to Docker and set up CI/CD, with tests that run on every pull "
                "request.",
                why="It names CI/CD, which the ad asks for.",
                answers=("Docker and CI/CD",),
                line="Moved four services",
            ),
        ),
    ),
    BOGS: Progress(
        moves=(Moved(18, _at(21, 0), "saved"), Moved(16, _at(18, 20), "applied")),
    ),
    VANS: Progress(
        moves=(
            Moved(15, _at(20, 40), "saved"),
            Moved(12, _at(19, 0), "applied"),
            Moved(5, _at(15, 30), "interview"),
        ),
        notes=(
            Note(5, _at(15, 32), "Petra from HR called, half an hour. There are seven developers, "
                 "and two of them work on the map. Next is a talk with those two."),
            Note(3, _at(20, 45), "Read up on PostGIS before the interview. They'll ask how I'd "
                 "find the vans closest to an address."),
        ),
        talks=(
            Talk("First call", -5, _at(15, 0), 30, "phone", people=("Petra Niemi, HR",)),
            Talk("Technical interview", 2, _at(13, 0), 60, "video",
                 place="Teams, the link is in Petra's email",
                 people=("Joonas Virta, works on the map", "Aino Salo, works on the map"),
                 notes="Have your editor open. You'll look at some code together."),
        ),
        rehearsed=(
            Rehearsed("opening", "about yourself", tries=(
                Try(2, _at(20, 30), spoken="opening.ogg", text="""\
I'm a backend developer at Saunavuoro, here in Tampere. People use our service to book the sauna \
or the laundry room in their building. I built it in Python, and I look after it too. The part I \
enjoy most is finding out why something is slow. Before that I studied computer science, and I \
helped first-year students with Java. I stopped at your ad because of the map. Somebody looks at \
it all day, so it should be fast. That's work I'd like to do."""),
            )),
            Rehearsed("work", "Make the map", ready=True, notes="""\
The search at Saunavuoro: 2 s, then 300 ms. Query plan first, then the index on room and start time.
Ask them which part is slow, the data or the drawing.""", tries=(
                Try(2, _at(20, 45), """\
We had a page at Saunavuoro that showed the free times, and people complained about it. They \
didn't know whether it was doing anything. I looked at what the database did, and it read the \
whole table for every search. So we added an index and changed the query a bit, and then the \
complaints stopped. It was the first time I'd looked at a query plan."""),
                Try(1, _at(21, 5), """\
At Saunavuoro the search for free times took 2 seconds, and people pressed the button twice \
because nothing happened. I looked at the query plan first. It read every booking we'd ever had \
to find the few for one evening. So I added an index on the room and the start time, tried it on \
a copy of the real data, and it went down to 300 milliseconds. With your map I'd begin the same \
way: first find out what people wait for, the data or the drawing."""),
            )),
            Rehearsed("language", "suomeksi", notes="""\
Moi, olen Mira. Olen ohjelmistokehittäjä Tampereelta. Opiskelen suomea joka tiistai, ja ymmärrän \
jo enemmän kuin puhun."""),
            Rehearsed("practical", "like to earn", asked=True, ready=True, notes="""\
I told Petra 4,400. She said that's within what they pay."""),
            Rehearsed("for_them", "How do you find the vans closest to an address today?"),
        ),
    ),
    CLINICS: Progress(
        moves=(
            Moved(32, _at(8, 15), "saved"),
            Moved(29, _at(18, 45), "applied"),
            Moved(22, _at(10, 20), "interview"),
            Moved(2, _at(16, 5), "offer"),
        ),
        next_step=("Tell Kelopuu yes or no", 3),
        notes=(
            Note(22, _at(10, 25), "First interview is next week, with Sami and Elina. They want to "
                 "hear about the booking page."),
            Note(14, _at(17, 50), "Went well. We looked at how a clinic moves an appointment, and "
                 "I said I'd ask before moving anyone else's. Elina liked that."),
            Note(2, _at(16, 10), "Offer by phone: 4,300 euros a month, hybrid, and a Finnish "
                 "course on work time. They'd like to hear from me soon."),
        ),
        talks=(
            Talk("First interview", -14, _at(16, 0), 75, "on_site", place="Their office in Kaleva",
                 people=("Sami Aho, team lead", "Elina Koski, product")),
        ),
        rehearsed=(
            Rehearsed("own", "How do you find out what people need when they can't tell you?",
                      asked=True, notes="""\
Watch them use it. I sat next to three residents while they booked a sauna, and two of them looked \
for the button in the wrong corner."""),
        ),
    ),
    READING: Progress(
        moves=(
            Moved(27, _at(20, 30), "saved"),
            Moved(25, _at(19, 10), "applied"),
            Moved(16, _at(11, 0), "closed", "rejected"),
        ),
        notes=(
            Note(16, _at(11, 5), "They went with someone who speaks fluent Finnish. The ad did say "
                 "so."),
        ),
    ),
    TILLS: Progress(
        moves=(
            Moved(50, _at(19, 0), "saved"),
            Moved(48, _at(18, 0), "applied"),
            Moved(18, _at(18, 40), "closed", "no_answer"),
        ),
    ),
}  # fmt: skip

# Real jobs, the best that aren't on her board yet.
SAVED_LATELY = (
    Progress(moves=(Moved(1, _at(8, 20), "saved"),)),
    Progress(moves=(Moved(3, _at(21, 15), "saved"),)),
)

SEARCHES = (
    Kept("Python in Finland", Search(q="python", country=["FI"]), 2, _at(20, 40)),
    Kept(
        "Remote, no Finnish needed",
        Search(kind=["software"], work_mode=["remote"], finnish=["not_asked"]),
        3,
        _at(21, 5),
    ),
)

PAPERS = (
    Paper("work.pdf", 20, _at(19, 15)),
    Paper("course.pdf", 20, _at(19, 20)),
    Paper("sample.pdf", 20, _at(19, 25)),
    Paper("reference.pdf", 6, _at(21, 40)),
)

# What she wrote herself, for a letter that sounds like her.
HER_TEXTS = (
    (
        "A mail about the bus map",
        """\
Hi Sanna,

Thanks for asking about the map. It's quite a small thing, but I like it. I built it in the \
autumn when I moved to Hervanta and kept missing my bus. The city gives out the positions of all \
its buses, so I just had to put them on a map. That took one evening. Making it work on my old \
phone took three weeks!

What surprised me was how many people use it. My neighbour does, and so does the driver of the \
number 3, who told me that his bus was drawn on the wrong side of the river. He was right. I'd \
mixed up two numbers.

So I still look after it. It isn't pretty, and I don't have time to make it pretty. But it tells \
you when to leave the house, and that's really all I wanted.

Shall I show it to your class? I could come on a Thursday.

Best wishes,
Mira""",
    ),
    (
        "For the house's newsletter",
        """\
The sauna in our house is always taken on Fridays, and nobody knew by whom. So I counted. There's \
a paper list on the wall, and I had photos of four months of it, because I'm that neighbour.

It turned out to be quite simple. Three flats had the same hour every week, and two of them hardly \
ever went. They weren't being rude. They'd written their names down in the winter and forgotten \
about it.

I put a note next to the list and asked everyone to cross out what they don't use. That was all! \
Now there's a free hour on most Fridays, and somebody has brought a plant.

I like problems like that. The answer is on the wall, and someone just has to read it.""",
    ),
)
# How she signs her letters.
SIGNATURE = Ink.model_validate_json(Path(__file__).with_name("signature.json").read_text())

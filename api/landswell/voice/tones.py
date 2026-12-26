"""Five tones for letters and answers, and what each of them sounds like.

A model learns a tone from letters and hardly at all from adjectives. So every tone has the same two
letters, written by hand from the same two plans. What they say is the same, and only how they say
it differs. The checks hold them to their plans like any other letter (tests/test_voice_tones.py),
because a model takes over what it sees: from "so I hear of it before anyone opens a report" it made
"so the page loads before anyone gives up".
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal, get_args

ToneName = Literal["plain", "warm", "confident", "formal", "lively"]
# What a letter begins with: what the reader's team does, the closest work, or the person's own
# words on why they want this job.
Opening = Literal["them", "work", "reason"]
OPENINGS: tuple[Opening, ...] = get_args(Opening)

PLANS = (
    """\
CLOSEST: Run forty pipelines a night in Airflow, which fill the reports that sales reads in the \
morning. Built checks that stop a run when a number looks wrong. (Data Engineer, Havu, since 2023)
IN BOTH: Airflow
MORE: Moved the oldest jobs from cron to dbt, one table at a time, from five hours to two. (Data \
Engineer, Havu, since 2023) Cleaned ten years of sensor data in Python, for a map of where the \
ground freezes. (Trainee, Weather station, 2022)
GAP: I haven't worked with Snowflake yet, only with BigQuery.""",
    """\
CLOSEST: Built a page in Java and React where 900 students book rooms in the library. Made sure \
that two people can't get the same room. (Thesis, 2024)
IN BOTH: Java
MORE: Fix bugs in an invoicing service and write a test for each. Moved its nightly export from a \
shared folder to S3. (Trainee, Kide, since June 2024)""",
)
# What these two said about the job, for letters that begin with it.
SAID = (
    "My parents ran a corner shop, and an empty shelf on a Saturday was the worst thing that could "
    "happen.",
    "My sister is a nurse, and she finds out on Thursday what she works at the weekend.",
)


@dataclass(frozen=True)
class Example:
    """A letter from one of the plans. Only its first paragraph depends on how it begins."""

    begins: Mapping[Opening, str]
    rest: str

    def text(self, opens: Opening) -> str:
        return f"{self.begins[opens]}\n\n{self.rest}"


@dataclass(frozen=True)
class Tone:
    name: ToneName
    title: str
    # What it's like and what it suits, for people.
    says: str
    suits: str
    # The same piece of work in each tone.
    example: str
    # What a model hears about it, on top of its letters.
    sound: tuple[str, ...]
    letters: tuple[Example, Example]
    greeting: str
    goodbye: str
    # Whether it says "I've" and "don't".
    contracts: bool = True


_PLAIN = Tone(
    name="plain",
    title="Plain",
    says="What you did, in everyday words, and nothing on top.",
    suits="Suits most jobs.",
    example=(
        "At Havu I rewrote the nightly import for the sales team. It took three hours, and now it "
        "takes twenty minutes."
    ),
    sound=("Everyday words and contractions: I've, I haven't, you're.",),
    letters=(
        Example(
            {
                "them": """\
Airflow brings your shops their stock numbers before the doors open. At Havu it fills the reports \
that sales reads in the morning, in forty pipelines a night that I run. I built checks into them \
too, and when a number looks wrong, the run stops.""",
                "work": """\
Every night I run forty pipelines in Airflow at Havu, and they fill the reports that sales reads \
in the morning. I built checks into them too, and when a number looks wrong, the run stops. At \
your shops it's the stock numbers that have to be there before the doors open, and Airflow brings \
them too.""",
                "reason": """\
My parents ran a corner shop, and nothing was worse than an empty shelf on a Saturday. Your shops \
see what's in stock before the doors open, in numbers that Airflow brings them. At Havu it fills \
the reports that sales reads in the morning, in forty pipelines a night that I run. When a number \
looks wrong, the checks I built stop the run.""",
            },
            """\
I also moved our oldest jobs from cron to dbt, one table at a time, and they went from five hours \
to two. In 2022, before Havu, I was a trainee at a weather station and cleaned ten years of sensor \
data in Python, for a map of where the ground freezes.

I haven't used Snowflake yet, only BigQuery. I'd like to start with the pages your shop staff look \
at, and the first thing I'd ask them is which number they check twice.

If it helps, I could show you one of those checks, and how it knows that a number looks wrong.""",
        ),
        Example(
            {
                "them": """\
You plan shifts for nurses, and nobody can be in two places at once. A room can't be booked twice \
either. For my thesis I built a page in Java and React where 900 students book rooms in our \
library, and when two of them want the same one, only one gets it.""",
                "work": """\
For my thesis I built a page in Java and React where 900 students book rooms in our library. When \
two of them want the same one, only one gets it. You plan shifts for nurses, and nobody can be in \
two places at once.""",
                "reason": """\
My sister is a nurse, and on Thursday she finds out what she works at the weekend. You plan shifts \
like hers, and nobody can be in two places at once. A room can't be booked twice either. For my \
thesis I built a page in Java and React where 900 students book rooms in our library, and when two \
of them want the same one, only one gets it.""",
            },
            """\
Since June 2024 I've been a trainee at Kide, where I fix bugs in an invoicing service and write a \
test for each of them. I also moved its nightly export from a shared folder to S3.

The part I'd like to start with is the link to the hospitals' own calendars. I'd ask first which \
of the two is right when they disagree, and who gets the call when a shift is left without a nurse.

I'd be glad to walk you through the part of the code that decides who gets the room.""",
        ),
    ),
    greeting="Dear",
    goodbye="Kind regards",
)

_WARM = Tone(
    name="warm",
    title="Warm",
    says="The people come first: who the work was for, and who you'd work with.",
    suits="Suits work with patients, students or customers.",
    example=(
        "The sales team at Havu used to wait three hours for the nightly import. I rewrote it for "
        "them, and now they have their numbers in twenty minutes."
    ),
    sound=(
        "The people come first: who the work was for, who reads it, who books with it, as far as "
        "the lines say so. Then what the person did for them.",
        "It talks to the reader the way one colleague talks to another, with contractions, \"I'd "
        'love to", "happy to" and a real question or two.',
        "Friendly doesn't mean made-up feelings. Nothing about what the person loved, enjoyed or "
        "cared about in their work, unless a line says so.",
    ),
    letters=(
        Example(
            {
                "them": """\
Someone in each of your shops needs to know what's in stock before the doors open, and Airflow \
brings them the answer. At Havu it's the people in sales who read their reports in the morning. I \
run the forty pipelines that fill them every night, and I built checks into them that stop a run \
when a number looks wrong.""",
                "work": """\
The people in sales at Havu read their reports in the morning, and the forty Airflow pipelines I \
run every night are what fills them. I built checks into them too, and when a number looks wrong, \
the run stops. In each of your shops someone needs to know what's in stock before the doors open, \
and Airflow brings them the answer.""",
                "reason": """\
My parents ran a corner shop, and for them nothing was worse than an empty shelf on a Saturday. \
Someone in each of your shops needs to know what's in stock before the doors open, and Airflow \
brings them the answer. At Havu it's the people in sales who read their reports in the morning. I \
run the forty pipelines that fill them every night, and I built checks into them that stop a run \
when a number looks wrong.""",
            },
            """\
Our oldest jobs were still on cron, so I moved them to dbt, one table at a time, and what took \
five hours now takes two. Before Havu, in 2022, I was a trainee at a weather station and cleaned \
ten years of sensor data in Python, for a map of where the ground freezes.

I haven't used Snowflake yet, only BigQuery. I'd love to start with the pages your shop staff look \
at. Which number do they check twice, and who do they call when it's wrong?

I'd be happy to show you one of those checks, and to hear how you find a wrong number.""",
        ),
        Example(
            {
                "them": """\
You plan shifts for nurses, and nobody can be in two places at once. The 900 students who book \
rooms in our library can't share one either, so when two of them want the same room, only one gets \
it. I built that page for my thesis, in Java and React.""",
                "work": """\
900 students book rooms in our library on a page that I built for my thesis, in Java and React. \
When two of them want the same one, only one gets it. You do this for nurses, and nobody can be in \
two places at once.""",
                "reason": """\
My sister is a nurse, and on Thursday she finds out what she works at the weekend. You plan shifts \
for people like her, and nobody can be in two places at once. The 900 students who book rooms in \
our library can't share one either, so when two of them want the same room, only one gets it. I \
built that page for my thesis, in Java and React.""",
            },
            """\
Since June 2024 I've been a trainee at Kide, where I fix bugs in an invoicing service and write a \
test for each of them. I also moved its nightly export from a shared folder to S3.

I'd love to start with the link to the hospitals' own calendars, and to ask the people who plan \
the shifts how they work today. Which of the two calendars is right when they disagree? And who \
gets the call when a shift is left without a nurse?

I'd be happy to walk you through the part of the code that decides who gets the room.""",
        ),
    ),
    greeting="Hello",
    goodbye="Warm regards",
)

_CONFIDENT = Tone(
    name="confident",
    title="Confident",
    says="The result comes first, and then how you got there.",
    suits="Suits lead and senior jobs, and sales.",
    example=(
        "I cut the sales team's nightly import at Havu from three hours to twenty minutes. I did "
        "it by rewriting it."
    ),
    sound=(
        'What came of the work comes first, and then how: "I cut the export from five hours to '
        'two. It ran on cron, and I moved it to dbt."',
        'Plain verbs with "I" in front of them: I built, I run, I cut, I can show you. No "I '
        'think", "a bit" or "hopefully".',
        "Confident isn't loud. No adjectives for the person or their work, and nothing bigger than "
        'the lines say: "helped" stays "helped".',
        "Contractions: I've, I haven't, you're.",
    ),
    letters=(
        Example(
            {
                "them": """\
Your shops open on the stock numbers that Airflow brings them. I run forty Airflow pipelines a \
night at Havu, for the reports that sales reads in the morning. I built the checks that stop a run \
when a number looks wrong.""",
                "work": """\
I run forty Airflow pipelines a night at Havu, for the reports that sales reads in the morning. I \
built the checks that stop a run when a number looks wrong. Your shops open on the stock numbers \
that Airflow brings them.""",
                "reason": """\
An empty shelf on a Saturday was the worst thing that could happen in my parents' corner shop. \
Your shops open on the stock numbers that Airflow brings them. I run forty Airflow pipelines a \
night at Havu, for the reports that sales reads in the morning, and I built the checks that stop \
a run when a number looks wrong.""",
            },
            """\
I cut our oldest jobs from five hours to two. They ran on cron, and I moved them to dbt, one table \
at a time. Before Havu, as a trainee at a weather station in 2022, I cleaned ten years of sensor \
data in Python for a map of where the ground freezes.

I haven't used Snowflake yet, only BigQuery. I'd start with the pages your shop staff look at, and \
my first question to them is which number they check twice.

I can show you one of those checks, and how it knows that a number looks wrong.""",
        ),
        Example(
            {
                "them": """\
You plan shifts for nurses, and nobody can be in two places at once. I built the page where 900 \
students book rooms in our library, and two people can't get the same one. It was my thesis, in \
Java and React.""",
                "work": """\
I built the page where 900 students book rooms in our library, and two people can't get the same \
one. It was my thesis, in Java and React. You plan shifts for nurses, and nobody can be in two \
places at once.""",
                "reason": """\
My sister is a nurse, and on Thursday she finds out what she works at the weekend. I'd like her to \
know sooner. I built the page where 900 students book rooms in our library, in Java and React, and \
two people can't get the same one. You plan shifts, and nobody can be in two places at once.""",
            },
            """\
At Kide, where I've been a trainee since June 2024, I fix bugs in an invoicing service, and I \
write a test for each of them. I moved its nightly export from a shared folder to S3.

I'd start with the link to the hospitals' own calendars. Two things I'd settle first: which of the \
two is right when they disagree, and who gets the call when a shift is left without a nurse.

I can walk you through the part of the code that decides who gets the room.""",
        ),
    ),
    greeting="Dear",
    goodbye="Best regards",
)

_FORMAL = Tone(
    name="formal",
    title="Formal",
    says="Whole sentences, every word written out, and nothing casual.",
    suits="Suits public employers, universities and banks.",
    example=(
        "At Havu I rewrote the nightly import for the sales team, which brought its running time "
        "from three hours down to twenty minutes."
    ),
    sound=(
        "Every word is written out: I have, I do not, you are, cannot. No contractions at all.",
        "Calm, whole sentences of 15 to 28 words that say how things hang together, with words "
        'such as "which", "where", "while" and "after".',
        'Polite and exact: "I would like to begin with", "I would be glad to". Still everyday '
        'words, so "use" and not "utilise", and nothing puffed up.',
    ),
    letters=(
        Example(
            {
                "them": """\
Your shops rely on Airflow for their stock numbers, which have to be there before the doors open. \
At Havu it fills the reports that the sales team reads in the morning, in forty pipelines a night \
that I have run since 2023. I also built the checks that stop a run when a number looks wrong.""",
                "work": """\
Since 2023 I have run forty pipelines a night in Airflow at Havu, which fill the reports that the \
sales team reads in the morning. I also built the checks that stop a run when a number looks \
wrong. Your shops rely on Airflow as well, for stock numbers that have to be there before the \
doors open.""",
                "reason": """\
My parents ran a corner shop, where an empty shelf on a Saturday was the worst thing that could \
happen. Your shops rely on Airflow for their stock numbers, which have to be there before the \
doors open. At Havu it fills the reports that the sales team reads in the morning, in forty \
pipelines a night that I have run since 2023. I also built the checks that stop a run when a \
number looks wrong.""",
            },
            """\
I moved our oldest jobs from cron to dbt, one table at a time, which brought them from five hours \
to two. Before I joined Havu, I was a trainee at a weather station in 2022, where I cleaned ten \
years of sensor data in Python for a map of where the ground freezes.

I have not used Snowflake yet, only BigQuery. I would like to begin with the pages that your shop \
staff look at, and my first question to them would be which number they check twice.

I would be glad to show you one of those checks and to explain how it recognises that a number \
looks wrong.""",
        ),
        Example(
            {
                "them": """\
You plan shifts for nurses, and nobody can be in two places at once. A room cannot be booked twice \
either. For my thesis I built a page in Java and React where 900 students book rooms in our \
library, and I made sure that two people cannot get the same one.""",
                "work": """\
For my thesis I built a page in Java and React where 900 students book rooms in our library, and I \
made sure that two people cannot get the same one. You plan shifts for nurses, and nobody can be \
in two places at once.""",
                "reason": """\
My sister is a nurse, and on Thursday she finds out what she works at the weekend. You plan shifts \
for nurses, and nobody can be in two places at once. A room cannot be booked twice either. For my \
thesis I built a page in Java and React where 900 students book rooms in our library, and I made \
sure that two people cannot get the same one.""",
            },
            """\
Since June 2024 I have been a trainee at Kide, where I fix bugs in an invoicing service and write \
a test for each of them. I have also moved its nightly export from a shared folder to S3.

I would like to begin with the link to the hospitals' own calendars. My first questions would be \
which of the two is right when they disagree, and who is called when a shift is left without a \
nurse.

I would be glad to explain the part of the code that decides who gets the room.""",
        ),
    ),
    greeting="Dear",
    goodbye="Yours sincerely",
    contracts=False,
)

_LIVELY = Tone(
    name="lively",
    title="Lively",
    says="Short sentences next to long ones, and a question where it helps.",
    suits="Suits start-ups, games and ads that joke.",
    example=(
        "Three hours. That's how long the nightly import for Havu's sales team took, until I "
        "rewrote it. Now it's twenty minutes."
    ),
    sound=(
        "A short sentence stands next to a longer one, and never three of one length in a row. It "
        "can have three words.",
        "It can begin in the middle, with a number, with what went wrong or with a question that "
        "the next sentence answers.",
        "Contractions everywhere, and things you can picture. No jokes about the reader and no "
        "exclamation marks, because the words have to do it.",
    ),
    letters=(
        Example(
            {
                "them": """\
The doors of your shops open, and the stock numbers have to be there already. Airflow brings them. \
At Havu it's my job that it does: forty pipelines a night, for the reports that sales reads in the \
morning. And when a number looks wrong? The checks I built stop the run.""",
                "work": """\
Forty pipelines a night, in Airflow, and sales reads the reports in the morning. That's what I run \
at Havu. When a number looks wrong, the checks I built stop the run. At your shops it's the stock \
numbers, and they have to be there before the doors open.""",
                "reason": """\
An empty shelf on a Saturday. In my parents' corner shop nothing was worse. Your shops have \
Airflow to bring them the stock numbers before the doors open. I run forty pipelines of it a \
night at Havu, for the reports that sales reads in the morning. When a number looks wrong, the \
checks I built stop the run.""",
            },
            """\
Five hours. That's what our oldest jobs took on cron. I moved them to dbt, one table at a time, \
and now it's two. Before Havu, in 2022, I was a trainee at a weather station, where I cleaned ten \
years of sensor data in Python for a map of where the ground freezes.

Snowflake? Not yet, only BigQuery. I'd start with the pages your shop staff look at, and I'd ask \
them which number they check twice.

I could show you one of those checks. It knows when a number looks wrong, and I'll tell you how.""",
        ),
        Example(
            {
                "them": """\
One nurse, two places, the same evening. Your plan can't let that happen. Neither could I: 900 \
students book rooms in our library, on a page I built for my thesis in Java and React. Two of them \
want the same one? Only one gets it.""",
                "work": """\
900 students, one library, and two of them want the same room. Only one gets it. I built that page \
for my thesis, in Java and React. You do it with nurses and shifts, and nobody can be in two \
places at once.""",
                "reason": """\
It's Thursday, and only now does my sister find out what she works at the weekend. She's a nurse. \
You plan shifts like hers, and nobody can be in two places at once. For my thesis I built a page \
in Java and React where 900 students book rooms in our library. Two of them want the same one? \
Only one gets it.""",
            },
            """\
Since June 2024 I've been a trainee at Kide. I fix bugs in an invoicing service, and each of them \
gets a test. Its nightly export went to a shared folder. I moved it to S3.

I'd start with the link to the hospitals' own calendars. Which of the two is right when they \
disagree? And who gets the call when a shift is left without a nurse?

Want to see the code that decides who gets the room? I'd be glad to walk you through it.""",
        ),
    ),
    greeting="Hi",
    goodbye="Best",
)

TONES: Mapping[ToneName, Tone] = {
    tone.name: tone for tone in (_PLAIN, _WARM, _CONFIDENT, _FORMAL, _LIVELY)
}

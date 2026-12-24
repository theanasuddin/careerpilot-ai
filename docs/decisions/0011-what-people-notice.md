# 11. Rules say what people would notice in a CV

Date: 2026-12-24. Status: accepted.

## Context

LaTeX makes a CV look good, but what's in it decides. Someone who goes through fifty CVs in an afternoon
sees at once that there's no phone number, that a job has nothing under it, or that a year is missing.
The person who wrote it has read it too often to see that.

## Decision

"What people notice" stands beside the profile. It's a list of what a recruiter would miss or stumble
over, with the reason, and a button that goes to the field where it can change. What matters most comes
first, and three are shown until someone wants to see the rest. When there's nothing, it says so.

Most of it is what guides for the job market in Finland tell people:

| What a CV should have | Who says so |
| --- | --- |
| A phone number, and the city | Aalto University, the University of Turku, TEK |
| A link to LinkedIn, or to one's work | TEK. For Turku it's optional |
| One line or a few sentences on who it's about, three or four at most | TEK, Aalto |
| What someone did in a job, and what came of it | Aalto, TEK |
| Numbers that show how much, how often or how fast | TEK |
| Points that begin with what someone did | TEK |
| The newest first, with month and year | TEK. The order is in all four guides |
| A word about every long gap | Aalto |
| How well someone speaks each language, and always how much Finnish | Aalto, Turku |
| No typos (decision 12) | Aalto, Metropolia |

The numbers behind it are ours. A gap counts from a year on, a job needs points when it ended less than
ten years ago, and more than 40 skills, eight points under one job or 45 words in one point are too
many.

Rules find all of it, not a model. That's free and takes no time, it comes out the same twice, and each
line can name its source. Rules can't tell whether a point is any good, and the list doesn't pretend to.
Where a date leaves something open, they decide in the person's favour: "2022" may have been all of that
year.

Everything on the list can stay as it is. People have reasons we don't know, and some of them are none
of our business. "Leave it as it is" takes a line off the list for good, and one press brings it back.

Two things need no advice, because the paper can take care of them:

- A CV can name fewer skills than the profile. The design page offers 40, 30 or 20 to those who have
  more. The ones that a job asks for stay first, then the ones that most of the jobs, projects and
  studies show. The profile keeps them all, and jobs are still compared with all of them.
- All points end the same way, with a full stop or without one, whichever most of them have.

## Options we turned down

- A score out of 100. It would tell someone how far they are from perfect, but not what to do, and
  nobody could say where the number comes from.
- A model that judges the CV. It would say something else each time, find fault to have something to
  say, and use up the free questions of the day. For one job a model does help (decision 7), because
  it has the ad to go by.
- Asking before each download whether they're sure. The list has its place, and a link with the number
  of open points stands next to every CV.

## What it means

- `cv/noticed.py` has the rules, and `tests/test_cv_noticed.py` a case for each. A new one needs a
  source or a question that a reader would have, and a place on the profile page where people can do
  something about it.
- The list is about the profile, so it's the same for every job.
- What someone leaves as it is stands in `preferences.cv_left_as_is`. Exports, deletion and copies of
  the demo take it along.

Sources: [Aalto University](https://www.aalto.fi/en/student-guide/writing-a-cv), the
[University of Turku](https://sites.utu.fi/rekry/en/cv/), TEK, the engineers' union
([a CV with notes, PDF](https://www.tek.fi/sites/default/files/attachments/_tek-lehti_cv-havainnollistus_eng.pdf)),
and [Job Market Finland](https://tyomarkkinatori.fi/en/personal-customers/search-for-work/tips-for-finding-a-job),
all read in December 2026.

# 4. Arithmetic makes the scores, models compare and explain

Date: 2026-12-22. Status: accepted.

## Context

Every open job needs a score for how well it fits each person, and people have to be able to
see where the score comes from. There are about 1,400 open ads. A profile can change several
times a day, and so can the preferences next to it. The free models allow a few hundred
requests a day.

## Decision

A score is plain arithmetic over what's already known: the profile, the preferences and what
the rules in decision 3 found in the ad. Six parts each get a value from 0 to 1 and count by
weight.

| Part | Weight | Compares |
| --- | --- | --- |
| Skills | 35 | what the ad asks for, must-haves twice as much as a plus, with part credit for a related skill |
| Experience | 20 | years and level |
| Kind of work | 15 | the title with the job titles someone wants, and the ad's meaning with the profile's |
| Languages | 15 | each language the job needs with the person's level |
| Place | 10 | city or country, way of working, type of contract |
| Education | 5 | the degree |

Four limits hold a score down whatever else fits: a language the person doesn't speak (40), a
level far from theirs (50), few of the must-have skills (50) and another line of work (35).
When the ad leaves room for doubt the limit is 20 to 30 points higher. From 75 a job is a
strong match and from 55 a possible one. Everyone can change the weights and switch limits
off.

Meaning is compared with vectors from an embedding model, bge-m3 on Cloudflare, and decides 6
of the 100 points. It recognises related work that shares no skill names, but it can't say
why two texts are close, so it doesn't get more than that. It also settles what a title
leaves open: when the rules don't know the kind of work and the text is far from the profile,
the job is in another line of work.

Skills bring others along: someone who knows PostgreSQL knows relational databases, and
someone who writes REST APIs designs them. A related skill counts for part of the points, and
that can go one way only. C++ is most of the way to object-oriented programming, but
object-oriented programming says nothing about C++.

A language model never sees or sets a score. When someone asks, one writes down why a job
fits, what's missing and what to put first in an application. It gets the ad and the profile,
without name and contact details, as numbered lines. Each point has two sentences, one about
what the employer wants and one about what the person has done, and names the lines behind
both. The API shows those lines with the point.

Models like to describe people in the words of the ad: asked about an ad that wants
"production systems", one turned a hobby project into a production system. So the API holds
each sentence to its own side (`llm/grounding.py`). The skills and numbers in it have to be
there, and a word that only the other side uses makes the sentence fail. A point with a
sentence that fails is left out. When fewer than two reasons are left, the next model on the
list tries too, and the better answer counts.

To check the scores, someone rates 40 jobs without seeing them: the ten best by score, the
best few by each other way of ranking, and random picks from the rest. The report compares
the score with its variants and with a plain keyword search.

## Options we turned down

- Asking a model for the score: 1,400 calls for each change of a profile, a different answer
  each time, and no way to say what a point is worth.
- Ranking by vectors alone: the text of a job can be very close to a profile although the job
  is in the wrong country or needs fluent Finnish, and a vector can't say what's missing.
- Learning the weights from feedback: there are too few people and too few ratings. The
  ratings can still show which weights to change by hand.
- Having a second model check the first: it costs another request each time, and it can make
  the same mistake.

## Consequences

Scoring all 1,400 jobs for one person takes about a tenth of a second, so a change in
Settings shows at once. The same job and profile always get the same score.

The arithmetic knows only what the rules found. A requirement they miss doesn't count, and a
skill that isn't in the catalog can't match. The job page shows every line next to what on
the profile answers it, so a mistake is easy to spot.

The check on sentences compares words, not meaning. Now and then it leaves out a point that
was true, and a sentence made only of plain words can still say too much. That's why every
point can be opened to see its lines.

Raise `SCORER_VERSION` when the arithmetic changes. Every score is then made again the next
time someone opens the app or the scheduler runs.

## What the first ratings changed

One person rated 40 jobs on 2026-12-22. The numbers are in the README. Three things came out
of it:

- bge-m3 compares meaning instead of EmbeddingGemma 2. It did a little better inside the score
  and much better alone, with 7 jobs to apply to in its top ten instead of 5. The other model
  stays in the report until more people have rated.
- An unknown title no longer gets the benefit of the doubt when the text is far from the
  profile. An ad for a therapist had scored 56 that way.
- Ads that have been open for over a year keep their score and come last on Today. The good
  ones among them were as good as newer ads, but the same few would lead the page every day.

The weights and limits stayed as they were. Fitted to 40 answers from one person, they'd suit
the next person less.

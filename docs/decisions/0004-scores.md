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

Meaning is compared with vectors from an embedding model, EmbeddingGemma 2 on Cloudflare, and
decides 6 of the 100 points. It recognises related work that shares no skill names, but it
can't say why two texts are close, so it doesn't get more than that.

A language model never sees or sets a score. When someone asks, one writes down why a job
fits, what's missing and what to put first in an application. It gets the ad and the profile,
without name and contact details, as numbered lines and has to name the lines behind each
point. The API looks those lines up, shows them with the point, and drops any point that
mentions a skill or a number its lines don't have.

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

## Consequences

Scoring all 1,400 jobs for one person takes about a tenth of a second, so a change in
Settings shows at once. The same job and profile always get the same score.

The arithmetic knows only what the rules found. A requirement they miss doesn't count, and a
skill that isn't in the catalog can't match. The job page shows every line next to what on
the profile answers it, so a mistake is easy to spot.

Raise `SCORER_VERSION` when the arithmetic changes. Every score is then made again the next
time someone opens the app or the scheduler runs.

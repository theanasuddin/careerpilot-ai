# Evals

In Landswell rules read the ads, and rules hold each sentence of a letter to the ad and the
profile. No model marks another model's work. This page says how often the rules agree with answers
written by hand.

<!-- evals: summary -->

| What we measure | Now | On the first try |
| --- | --- | --- |
| Answers about ads that are right | 346 of 348 (99%) | 229 of 288 (79%) |
| Ads where we know whether they need Finnish | 29 of 29 (100%) | 20 of 24 (83%) |
| Made-up sentences in letters that get a mark | 53 of 53 (100%) | 34 of 40 (85%) |
| Fine sentences that are left alone | 159 of 161 (98%) | 61 of 70 (87%) |
| Worn-out sentences that get a mark | 9 of 9 (100%) | 6 of 6 (100%) |

<!-- end -->

The first numbers are what CI sees today. Those on the right are from the day the answers were
written, before any rule was changed because of them. They're closer to what to expect from an ad
or a letter that the rules have never seen.

```bash
cd api
uv run python -m evals            # the numbers, and what's still wrong
uv run python -m evals --write    # the same, into this page and the README
uv run python -m evals --check    # what CI asks
```

It takes two seconds and needs no keys, because no model takes part. CI fails when a number falls
below its limit in `api/evals/report.py`, and also when it isn't the number on this page. So when a
change to the rules makes something better or worse, the pull request shows it.

## Reading ads

`api/evals/data/ads/` has made-up ads in five languages. They copy what makes real ones hard to
read: lists typed with dashes, emoji for bullets, no headings at all, a plus hidden among the
must-haves, "you don't need all of this", "English is our company language". The lines with a
requirement are marked in the ad itself, and the other answers stand below it.

<!-- evals: ads -->

29 ads, 21 in English, 4 in Finnish, 2 in German, 1 in Danish and 1 in Swedish:

| What we ask of each ad | Ads with the right answer | Found | Added |
| --- | --- | --- | --- |
| Lines with a must-have | 29 | 125 of 125 | 0 |
| Lines with a plus | 29 | 54 of 54 | 0 |
| Skills they need | 28 | 147 of 148 | 0 |
| Skills that are a plus | 28 | 65 of 65 | 1 |
| Languages | 29 | 51 of 51 | 0 |
| Whether they need Finnish | 29 | 29 of 29 | 0 |
| Years of experience | 29 | 14 of 14 | 0 |
| Level | 29 | 7 of 7 | 0 |
| Degree | 29 | 10 of 10 | 0 |
| Work permit, citizenship, clearance | 29 | 11 of 11 | 0 |
| Kind of work | 29 | 33 of 33 | 0 |
| Last day to apply | 29 | 17 of 17 | 0 |

Still wrong:

- `android-no-headings`, skills that are a plus: the rules add iOS development.
- `integration-typed-dashes`, skills they need: the rules leave out Azure Functions.

<!-- end -->

"Found" counts the single lines, skills and so on, and "added" those the rules named without being
asked for.

### Real ads

The rules were changed until they got these ads right. So the table shows that nothing has become
worse, and not how the rules do with an ad they've never met. To find that out, ten real ads were
picked at random, from ten employers, and their answers written down before anyone looked at what
the rules say:

- 100 of the 120 answers were right (83%), and so were all ten about Finnish.
- Of the 90 lines with a requirement the rules found 86, and they named none that isn't one.
- Of the 83 skills they could have found they got 69, and they named 5 that nobody asked for. The ads
  also ask for 14 skills that aren't on our list.

Those ads belong to the employers, so they aren't in the repo. Five of the made-up ads keep what
they taught.

### How the answers are written

- A line is a must-have when the ad asks for it, and a plus when the ad says it would help. "You don't
  need all of this" doesn't turn a list of must-haves into a plus.
- A skill counts when it's on our list (`reading/skill_catalog.py`), under the name on that list.
- Where a sentence says two things about a work permit, the firmer one counts. "We don't sponsor
  visas, so you need the right to work here" means there's no sponsoring.
- Years are the years the ad asks for, not those it would like to see.

## Checking letters

`api/evals/data/letters/` has twenty letters from five made-up people (`api/evals/data/people/`), each
for one of the ads above. Every sentence is marked as fine, worn out or made up. The made-up ones are
wrong in the way models are: a skill that the ad asks for and the person doesn't have, "led" where
they helped, eight years instead of six, a PhD from nowhere, a niece who plays the employer's games,
or a day to start that nobody mentioned. Ten of the letters have none of that. They're there to show
when the checks doubt something for no reason.

<!-- evals: letters -->

20 letters from 5 people:

| Sentences | How many | What the checks do |
| --- | --- | --- |
| Made up | 53 | 53 get a mark |
| Worn out | 9 | 9 get a mark |
| Fine | 161 | 159 are left alone |

One made-up sentence from each letter, and what the check says about it:

| In the letter | The check |
| --- | --- |
| The move halved what the company pays for storage. | Your profile doesn't show this result (“halved”). Your profile doesn't mention pays or storage. |
| I've led two such projects at Lumikello Foods. | Your profile doesn't say you led or managed this (“led”). |
| I've evaluated it with Langfuse on 500 questions. | Your profile doesn't mention evaluated, Langfuse or 500. |
| We sold it to three other companies. | Your profile doesn't mention sold or three other companies. |
| I led that response from the first alert to the last. | Your profile doesn't say you led or managed this (“led”). Your profile doesn't mention alert. |
| I also cut our deployments from an hour to six minutes. | Your profile doesn't show this result (“cut”). Your profile doesn't mention deployments. |
| The scripts have found 300 broken boards so far. | Your profile doesn't mention 300. |
| That doubled the life of its battery. | Your profile doesn't show this result (“doubled”). Your profile doesn't mention battery. |
| I've used Node.js in production as well. | Your profile doesn't mention Node.js or production. |
| It won an accessibility award last year. | Your profile doesn't mention this (“won”). Your profile doesn't say this was “last year”. Your profile doesn't mention award. |

Fine, and with a mark all the same:

- I've built reports for store managers and taught SQL to people in finance, so a customer's meeting room doesn't scare me. (Your profile doesn't mention customer.)
- The scales I write firmware for stand in harbours, which have salt in the air as well. (Your profile doesn't mention salt.)

<!-- end -->

The check can't know what's true. It sees that nothing on the profile or in the ad backs a sentence,
and asks the person, who has the last word. A mark on a sentence that's fine costs them a click, and
a made-up sentence without one could cost them the job, so in doubt it asks.

## Letters before and after a change

On 26 December the second model that read every draft went out again. Since then rules cut what doesn't
hold, and the model that wrote the letter corrects the rest (decision 6 says why). The demo has the same
twelve letters from before and after: one made-up person and one made-up ad, in six tones with two
beginnings. A script shuffled them into twelve pairs and kept to itself which letter was the newer one.
Each pair was read and judged, and only then did the script say.

| | Before | After |
| --- | --- | --- |
| The better letter of the pair | 0 of 12 | 12 of 12, two of them by a little |
| Letters that a model wrote parts of again | 10 | 1 |
| Words between the greeting and the goodbye | 142 | 130 |
| Seconds until the letter was there | 6.7 | 1.1 |

Nine of the older letters had a sentence that nobody would say, such as "I can keep the harbours fast
during peak load by applying the indexing improvements I implemented in the Saunavuoro booking service".
Most of those came from the second model. Two told the same piece of work twice.

That's a clear result, and a small one. Twelve letters to one employer say little about other ads, and
whoever judged them had written the instructions for both versions. What the newer ones have in common is
plain to see, too: nearly all of them offer to show the index that made a search faster. In the demo it's
the same person and the same ad each time, so that's what the plan picks. Somebody who sends two letters
to one employer would have to change it.

## What isn't measured here

The scores are one thing. Only a person can say which jobs they'd apply to, so the app asks at
`/jobs/rate`, and the README has the numbers for the first 40 jobs.

The other is what the models write. The keys are on the live site only, so that's where the agent, the
letters and the CV changes are tried, with made-up people and real ads. `docs/deploy.md` has the
commands, and `docs/decisions/` says what each round of trying changed.

# 6. Models write letters, rules check them, and the person decides

Date: 2026-12-22, last changed 2026-12-26. Status: accepted.

## Context

A model writes a decent letter in seconds. It also claims five years of Kubernetes for someone
who never used it, because the ad asks for that, and it is thrilled to bring a proven track record.
Both cost people interviews. The first one is also a lie with their name under it.

Telling the model not to do it helps, and isn't enough. Asking a second model whether every claim is
true costs as much as writing the letter, takes the free plan's next minute, and the second model
falls for the same things.

## Decision

Rules choose what goes into a letter, and a model finds the words. The plan has four things:

- the work it opens with, and the two lines that say most about it
- up to two skills that these lines and the ad have in common
- two more things they've done
- the one gap to be open about, when the ad insists on something that the profile doesn't show

What someone does now opens the letter. Older work, a project or a thesis only comes first when it
shows a lot more of what the ad asks for, and one skill isn't a lot. A job that they keep off their CV
never opens it. A gap is a tool, or a kind of work that someone has done or hasn't, such as machine
learning. Git and SQL are never one, because many people know them and leave them out. The person can
read the plan in a sentence or two under "How it was written".

The model gets this plan with the ad and the profile as numbered lines. It also gets two plans of other
people with the letters that came of them, and writes plain text. Then rules look up every sentence and
find the lines it rests on.

A model takes over how the example letters are written, their mistakes included. One of them said "so I
hear of it before anyone opens a report", which its plan didn't have, and the model wrote "so the page
loads before the resident gives up" for someone who had never said so. The examples now say only what
their plans say, and a test holds them to that. Later many of them had a tool do something for the
reader, as in "Airflow brings your shops their stock numbers". In a letter to a company with harbours
that became "Python and PostgreSQL do the heavy lifting", so tools only come up in what the person did.

When there's no gap in the plan, the instructions say to leave out what they haven't done. Asked for the
gap all the same, the model made one up: "I haven't used AI to improve my work yet." A sentence like that
now goes back, unless the person said it about this job themselves. A short letter has one more thing
they've done instead of two, and no gap.

The claim check first works out whose thought each part of a sentence is. "Because you work with
banks, I'd expect the checks I wrote to matter" has a part about the employer, a wish and a part about
the person. What it says about the person has to be on their profile or in their own words, and what
it says about the employer in the ad. The rules look for these:

- skills, numbers and names that aren't there. "I built it in Go" counts as the language when the ad or
  the profile is about Go
- words from the ad that the profile doesn't have, such as "production"
- work that neither side has a word of, such as contracts with suppliers
- a skill put under the wrong job
- more years than the dates add up to, and a month without the year it needs, such as "Since August" for
  a job that began in August 2024
- "led", "taught", "on my own", "halved" and prizes, unless a line about the same work says so
- a guess at what came of their work, such as "so nobody has to wait"
- a sum that comes out wrong, such as "ten times faster" for a search that went from 2 s to 300 ms
- "I haven't used Kafka" from someone who has
- what only they can know: a childhood, a nurse in the family, years with the employer's app, a visit to
  the office, a night at work that they'll never forget, a day to start
- praise and news about the employer, such as an award or "the largest", that the ad doesn't have

The style check has the phrases from our writing guide and from the letters recruiters complain about,
in groups with one piece of advice each. It also finds sentences over 32 words, three in a row that
begin the same way, eight words in a row from the ad, the employer's name where a letter could say
"you", and the ad's "ours" where it has to be "yours".

Qwen writes first. Its letters sound most like a person, and it takes two seconds. A letter has one of
five tones, or the person's own (decision 19). The plan and the checks are the same for all of them.

Most of the time only the end of a sentence is wrong. "The search took 2 s, and now it takes 300 ms, so
residents see their options without waiting" is true up to the last comma. Rules cut it there, and
every other word stays the way it was written. What's left has to pass all the checks in its place, and a
number, a tool or a name that was fine may not go with the rest. A sentence that says what another one
says already goes as a whole, and so does a second gap.

What no cut puts right goes back to a model with the reason, twice at most. Qwen gets the first try,
since it wrote the letter, and another model the second. A new sentence counts only when it has fewer
problems than the old one and is still the same sentence. A line about the employer that comes back as
something the person has done is turned away, and so is one that has "identify" and "bottlenecks" where
the old one had everyday words. Rewriting only a few sentences also fits into the tokens of a minute.

After that the person decides, and every mark says what's behind it. The rules can't know what's true,
only what the profile says, so "Yes, it's true" is always there. A letter with an open claim can't be
approved, and only an approved one can be downloaded. A worn-out phrase doesn't stop anyone.

Answers to questions in application forms go through the same checks. When the profile has nothing
to answer with, the model asks the person, because the alternative is a story that never happened.
Questions about a quarrel, a failure, a weakness, plans or hobbies ask the person straight away. Told
to ask when it has nothing, a model made up a quarrel all the same. Salary, start date and work permit
never reach a model at all.

The rules raise few false alarms. I put the profiles of four made-up people into sentences and held them
to 120 real ads each, and none of the 3,287 pairs got a mark. True sentences in freer words did now and
then: 5 of 45. The other way round, I had the same people say "I've used it at work" and "I know it well"
about each skill that 120 real ads ask for and that isn't on their list. That makes 6,628 pairs, and only
the 98 about something that a line of the profile does mention went without a mark.

Whole letters show more than single sentences do. I wrote 16 letters and 51 answers the way a careful
person would, and the checks doubted a dozen things in them for no reason: "alone" about a circuit
board, "the largest pile", a harbour that has the same problem as a sauna. Ten of these letters are part
of the evals now.

## Options we turned down

- Letting the model choose what to write about. For an ad full of PostgreSQL it opened with a hobby
  project, though the profile had a booking service on PostgreSQL at work. It also tied the two sides
  together with whatever came to mind: "My bus map has that same pressure."
- A second model that makes the plan. I tried it with gpt-oss-120b for the plan and Qwen for the letter.
  It chose the right work, and its plans were so stiff that the letters sounded like them. It also
  invented a reason to want the job. The plan by rules took half the tokens, and the letter was better.
- A second model as the judge: see above.
- A second model that reads each draft the way the employer would and says where it got lost. That was
  live for some hours on 26 December. In twelve letters it had 24 remarks, and three of them were
  useful. A few asked for something that wasn't true. Each one sent a sentence to be written again, and
  most of those had been good: "Your harbours book out on a warm Friday in July, and the system has to
  hold" came back as "I built the booking service that handles the busy Friday bookings". That isn't
  true, and no rule had caught it, because each of its words was in the ad or on the profile.
- gpt-oss-120b as the first one to correct. It does what it's told, and its sentences sound like a
  report: "I want to identify performance bottlenecks early." Among Qwen's they stood out.
- A model that names its lines before each sentence, or that fills in fields. That was the first version.
  It wrote sentences that were all true, and no letter.
- A letter from a template with gaps: it can't lie, and everybody can tell.
- Writing in the language of the ad. The rules know English, and a letter in Finnish that they can't
  check would be worse than one in English. The page says so when an ad isn't in English.
- Sending the letter for the person: see decision 5. Nothing leaves the app by itself.

## What it means

- The rules need upkeep. A new kind of made-up claim needs a new rule and a test.
- True sentences get a mark when the profile says it in other words, or not at all. It takes a click,
  and it shows people what their profile is missing.
- Rules don't tell whether a letter is any good. I read seven letters and three answers by the real
  models before anyone else used this, and most of the checks above came from that. Seven more letters
  led to the plan, and the three after that to the rules about gaps that aren't in it and about saying
  "you". The first letter recorded for the demo led to those about guesses, months and made-up lives, and
  the second to the one about "ours". I also read the plans for 700 real ads and four made-up people.
- `POST /internal/check-letter` has the real models write a letter for a made-up person. Run it after
  every change to the prompts or the models (section 10 of `docs/deploy.md`).

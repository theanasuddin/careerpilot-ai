# 3. Rules read job ads, free models read CVs

Date: 2026-12-22. Status: accepted. Replaces the two model rows in decision 1.

## Context

CareerPilot has to show what each job asks for and turn a CV into a profile, still without
paying or leaving a card anywhere. Mistral, the choice in decision 1, no longer lets its
free plan use the API.

Two providers have free plans that need no card. Groq allows 100 requests and 200,000
tokens a day for each model, and 8,000 tokens a minute. Cloudflare Workers AI gives an
account 10,000 "neurons" a day. CareerPilot follows about 1,400 open ads of 6,000
characters on average, so reading each of them once with a Groq model would take two weeks.

A CV is personal data. Its owner also has to recognise every line of it later, in a letter
or an interview, so a model shouldn't reword it.

## Decision

Rules read the job ads. A catalog of 467 skills with their spellings, the headings that ads
use for requirements, and the ways they ask for languages, years and permits are enough to
list must-haves and say whether a job needs Finnish. All 1,400 ads take about 12 seconds,
and every finding quotes the ad's own line. A model only writes an English version of ads
in other languages, about 55 at the moment.

A model reads each CV. Groq's gpt-oss-120b goes first, then Qwen on Groq, then gpt-oss-120b
on Cloudflare. A model that says it's out of requests is left alone until the time it names.
When none can answer, the CV waits and the scheduler tries again, or the person goes on with
what the rules found: skills, languages and links.

The model sees numbered lines without email addresses, phone numbers, links, birth dates or
identity codes. It answers with line numbers for summaries and entries, and the text is
copied from the CV. Where a point starts and ends is read from the CV's own bullets and line
breaks, because models find the right jobs and projects but often cut a point in two, run
two together or forget a last line. Names, titles and dates that don't appear in the CV word
for word are marked. Nothing reaches the profile until its owner has checked the draft and
saved it.

Groq has Zero Data Retention switched on for the account. Neither provider trains on what
it's sent.

## Options we turned down

- Paid use of any provider: against the budget in decision 1.
- Reading ads with a model: too many for the free limits, and its answers would need
  checking against the ad anyway.
- Asking the model for finished text: shorter code, but it rewords and "improves" bullet
  points, and nobody would notice until an interview.
- One provider only: a busy minute or a retired model would stop CV reading altogether.

## Consequences

Rules miss requirements that are phrased in an unusual way, so every job page says that
they can and shows the full ad below. Adding a skill or a phrase means raising
`READER_VERSION`, after which the scheduler reads all ads again.

CV text goes to servers in the US. People are told so on the Documents page before they
upload anything.

Each person can have five CVs read and add 20 ads a day, so one busy tester can't use up
everyone's models. `POST /internal/check-models` asks every model to read a made-up CV,
which shows a renamed or retired one before it's needed.

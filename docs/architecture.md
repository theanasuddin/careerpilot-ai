# Architecture

Landswell has two deployable parts and one hosted backend service.

```mermaid
flowchart LR
  browser[Browser] -->|pages| web[Next.js app on Vercel]
  browser -->|JSON, bearer token| api[FastAPI on Vercel, Dublin]
  browser -->|sign-in| auth[Supabase Auth]
  web -->|refresh session cookies| auth
  api -->|SQL over the pooler| db[(Supabase Postgres)]
  api -->|check token signature| jwks[Supabase signing keys]
  api -->|CV files, with the person's token| storage[Supabase Storage]
  api -->|CVs, ads and goals, without contact details| models[Groq, then Cloudflare]
  api -->|ads and profiles, for vectors| embeddings[Cloudflare Workers AI]
  api -->|daily emails and alerts| mail[A Gmail account]
  browser & api -->|errors, without anything personal| sentry[Sentry]
```

## Web app (`web/`)

Next.js 16 with the App Router. Pages are static shells: the server sends the layout and
loading states, and the browser fetches the signed-in person's data from the API with
TanStack Query. That keeps pages fast and cheap to serve, and leaves one place, the API,
that decides who may see what.

`src/proxy.ts` runs before each app page. It refreshes the Supabase session cookies and
sends signed-out visitors to `/sign-in`. It is a convenience: the API checks the token on
every request whatever the proxy decides.

`/` is for people who don't know the app yet. It says what the app does and what it never does, shows
one match as an example, counts the open jobs (`/numbers`) and has a button for the demo and one for the
film (`/film`). Whoever is signed in goes on to `/today`.

Search engines get the pages that everyone can open (`PUBLIC_PAGES` in `src/lib/site.ts`): a sitemap,
one address for each page, and what it's about in the form they read (`components/seo`). `llms.txt` says
the same to assistants. The pages behind the sign-in ask not to be listed. The logo is drawn once
(`web/brand/mark.mts`), and `pnpm brand` makes everything else from it: the icons, the banner of the
README and the pictures that shared links show. `pnpm brand:screens` takes the README's pictures of the
app, from the demo.

Sign-in links land on `/auth/confirm`, which handles both Supabase link styles: a
`token_hash` (from our email templates, works in any browser) and a `code` (GitHub
sign-in, same browser only). A link from an email leads on to a page with a button, and only
the button signs in. Mail programs such as Outlook open links to check them, and each of ours
works once.

Supabase sends sign-in links only to confirmed addresses. For someone who was invited, that takes
the button in the invitation, which is good for an hour. Whoever came later could ask for a link
again and again, and none would arrive. So when Supabase refuses one, the sign-in page asks our API
to confirm the address (`POST /invitations/renew`) and then asks Supabase again. The API does that
only for people who were invited. Nobody else gets in that way, because the new link goes to the
same inbox as the invitation.

API types come from `web/openapi.json`, which the API writes. CI fails if either side
drifts.

## API (`api/`)

FastAPI, deployed as one Vercel Python function in Dublin (`dub1`), next to the
database. It reads the bearer token from each request and checks its signature against
the Supabase project's public keys (JWKS, cached for 10 minutes and fetched again when an
unknown key appears). Tokens must be unexpired, issued by our project, for the
`authenticated` audience and role.

Every query is scoped to the user id from the token. Tables live in a private `app`
schema that Supabase's public Data API doesn't expose, and row level security is on as a
second line of defence.

The function keeps no connection pool. It connects through Supabase's transaction pooler
(port 6543) with prepared statements off, which is what the pooler needs.

All errors have one shape, `{"error": {"code", "message", "fields"}}`, with messages
written for the person using the app. The web app shows them as they are.

## Database

Postgres 17 on Supabase Free, Ireland (`eu-west-1`). Alembic owns the schema. Migrations run from
GitHub Actions (`.github/workflows/migrate.yml`) through the session pooler and only add
things, so the running version keeps working while a new one deploys.

## Jobs

Jobs come from employers' public job boards on five applicant tracking systems:
Greenhouse, Lever, Ashby, Recruitee and Teamtailor. Each has a feed that needs no key.
`api/landswell/jobs/watchlist.py` lists the 47 boards Landswell started with, and anyone
signed in can add others.

They do that in Settings, with the employer's name or the address of its careers page, or by
adding a job from its link (`jobs/employers.py`). From a name we guess what its board may be
called, in five ways at most, and ask all five systems for it. From an address we take the name
in it, and don't open the page. The answer says how many jobs are open to people in Europe and
names three, so that they can tell whether it's the right employer. Once added, its board is read
like the others and everyone sees its jobs. The free database has room for some 5,000 open jobs, so
that's the limit for all employers, and one alone can bring 300.

```mermaid
flowchart LR
  cron[Supabase Cron, every minute] -->|pg_net POST with secret| tick[/internal/tick/]
  tick -->|due boards| tasks[(tasks table)]
  tasks -->|lease with SKIP LOCKED| fetch[Fetch a board]
  fetch -->|feed| ats[Greenhouse, Lever, Ashby, Recruitee, Teamtailor]
  fetch --> ingest[Clean, place, deduplicate]
  ingest --> jobs[(jobs and job_postings)]
```

Each run of the tick queues a fetch for every board whose next read is due, then works
through queued tasks for up to 40 seconds. Supabase Cron stops waiting after 55. A
failed task is tried again after 2, 8 and 32 minutes. A board is read again every four hours,
give or take ten percent, so the reads spread out. The same queue holds CVs that wait for a
model, daily rounds and emails, and those go before the boards.

Reading a board:

1. The connector turns the feed into a common shape (`sources/`).
2. The ad's HTML is cleaned down to paragraphs, lists, headings and links. The browser
   cleans it again before showing it.
3. Locations are matched against countries, cities and words such as EMEA. Jobs only
   outside Europe are dropped, unless someone imported that job by its link.
4. Postings are matched to jobs: first by the board's own ID, then by a fingerprint of
   employer, title and the start of the ad, then by an ad that is at least 90 percent the
   same with the same title. So one opening listed once per city shows up once.
5. Postings missing from the feed are closed, and a job closes when all its postings have.
   A job that comes back within two days keeps its place in the list.

When a board can't be read for two weeks, its jobs close, because nobody can say whether they're
still open. They come back with the board. A job that has been closed for 90 days is deleted with
everything we worked out about it (`jobs/cleanup.py`). It stays when it's on somebody's board or
when they judged it.

The Jobs page searches with Postgres full-text search over title, employer, department,
location and ad text, weighted in that order. Its filters stand in the address, so any list can
be bookmarked, and people can keep up to ten of them under a name (`saved_searches`). Each
saved search says how many jobs the boards have brought since the person last opened the new
ones in it. That number and the list behind it come from the same conditions, in
`jobs/listing.py`.

### Ads that people add

An ad from any other site belongs to the person who adds it, and nobody else sees it. Decision 16 has
the reasons.

```mermaid
flowchart LR
  link[A link] --> board{On a board we read?}
  board -->|yes| import[Read the board, the job is in]
  board -->|no| outside[Open the page]
  outside --> page[The ad on the page]
  browser[The page they have open] --> page
  file[PDF, Word, saved page, email] --> text[The ad in the text]
  copied[Copied text] --> text
  picture[Picture or scan] -->|a model copies the words| text
  page --> check[They check what we found]
  text --> check
  check --> job[(jobs)]
```

| File | What's in it |
| --- | --- |
| `core/outside.py`, `core/robots.py` | opens a page on any site, safely and only where programs are allowed |
| `jobs/finding.py` | what a link, a page, a text or a file leads to |
| `ads/look.py`, `ads/kind.py` | is there one ad, a list of jobs, a page that wants to see a person, or something else? |
| `ads/posting.py` | what the page tells search engines about its job |
| `ads/page.py`, `ads/tidy.py` | the ad on the page, without menus and other jobs |
| `ads/facts.py`, `ads/labels.py`, `ads/employer.py` | title, place and employer in the words around the ad |
| `ads/terms.py` | "remote three days a week" and "a permanent, full-time position" in the ad's sentences |
| `ads/plain.py`, `ads/glued.py` | the headings and points of a copied text, also when a site has stuck its lines together |
| `ads/files.py`, `documents/parts.py` | the text of a PDF, a Word file, a saved page or an email, with its headings |
| `ads/pictures.py`, `documents/scans.py` | pictures, cut into strips that a model can see whole |
| `jobs/added.py` | stores the job, takes corrections, deletes it |

`POST /jobs/look` takes a link or a text, `/jobs/look/page` a page from someone's browser and
`/jobs/look/files` files and pictures. They answer with the ad and its facts, or say why there's none
and what to do instead. `POST /jobs` stores the job. What the person says goes before what the rules
read: `jobs.stated` holds the difference, so reading the ad again changes nothing they've corrected.

In the web app, `web/src/components/jobs/add/` has the page and `web/src/lib/arrivals.ts` everything
that comes from elsewhere: the bookmark (`lib/bookmark.ts`), another page of the app, or the Share menu
of a phone. A small worker (`public/share.js`) holds on to what an Android phone shares until the page
takes it.

The tests use sites that we made up. To see how a real one comes out, run the workflow Links with its
address (`links.yml`). It opens the page the way the app does, prints what it found and stores nothing.

## What each ad asks for

Rules in `api/landswell/reading/` read every ad after it's stored. They split it into
sections by its headings, sort the lines into must-haves and nice-to-haves, find skills
from a list of some 1,200, and work out which languages, years of experience and permits the
employer wants. Which skill does instead of which is in `matching/related.py` (decision 17). Each finding keeps the line it came from. What a job pays and whom to ask
about it comes from the same rules (`salary.py`, `people.py`). The result lives in
`job_requirements`, and `READER_VERSION` marks which rules read an ad: raising it makes the
scheduler read them all again. `NORMALIZER_VERSION` in `jobs/ingest.py` does the same for how
titles, places and ad texts are cleaned, the next time each board is read.

CI measures how often these rules are right, on ads whose answers are written by hand. The numbers
are in `docs/evals.md`, and so are those about the checks for letters.

About one ad in fifty names the last day to apply. `reading/closing.py` finds it in English,
Finnish, Swedish, Danish and German, and fills in the year when the ad leaves it out. Many of
these ads stay up after that day. The best matches and the agent's searches then leave the job
out, while the Jobs page still lists it with the date.

An ad that isn't in English also gets an English title and summary from a model, which
translates the requirement lines one by one. A line it leaves out stays in the ad's own
language, and the original words are one click away. Raise `ENGLISH_VERSION` in
`jobs/reading.py` when the question to the model changes.

## CVs and the profile

```mermaid
flowchart LR
  file[PDF or Word file] --> text[Take out text and links]
  file --> bucket[(Private bucket)]
  text --> own[Take out interests, references and the like]
  own --> redact[Remove contact details, number the lines]
  own --> draft
  redact --> model[Model says what each line is]
  model --> draft[Copy the lines into a draft]
  text --> draft
  draft --> check[Person checks and corrects]
  check --> profile[(Profile)]
```

`documents/extract.py` takes the text out in reading order, two-column layouts included.
Scans have no text, so they're turned away with an explanation. `documents/own_sections.py`
finds interests, references, military service and driving licences by their headings, and no
model gets to see them (decision 14). `documents/redact.py` removes email addresses, phone
numbers, links, birth dates and Finnish identity codes. The model says which lines hold each
job, degree or project, and the text is copied from those lines, so the wording is always the
person's own. Models often put the wrong lines together, so `documents/points.py` finds out from
the CV itself where each point starts and ends: by its bullets, by sentences that go on, and by
lines that are full. The model's grouping counts only where that leaves a doubt. Anything the
model wrote that isn't in the CV word for word is marked on the screen where the person checks
the draft. `documents/headings.py` knows some 300 headings in four languages. They say where a part
begins, and the page of the design offers those that the person had.

Once it's checked, the draft takes the place of the profile. Only what someone keeps off their CV stays,
because the file couldn't have it (decision 15).

Files are in a private Storage bucket called `cvs`. The API has no key for it. It passes on
the person's own access token, and the bucket's policies let each person into the folder
named after their user ID.

## Matching

`matching/score.py` gives every open job a score from 0 to 100 for one person. Decision 4
lists its six parts, their weights and the limits. It's plain arithmetic over the profile, the
preferences and `job_requirements`, so it needs no model and can say what each part rests on.

```mermaid
flowchart LR
  ads[(job_requirements)] --> score[Six parts and four limits]
  profile[(Profile and preferences)] --> score
  ads --> vectors[Vectors of ads and profile]
  profile --> vectors
  vectors -->|part of the kind of work| score
  score --> matches[(matches)]
  matches --> pages[Jobs, Today and job pages]
```

Scores are stored in `matches`. Each person's row in `match_profiles` holds a hash of what the
scores were made from, and each score the time it was made. When a page asks for jobs, the API
first scores again whatever has changed since: everything after an edit of the profile or the
settings, or only the ads that are new. For 1,400 ads that takes about 0.1 seconds.

The scheduler makes the vectors, 16 ads at a time, and stores them in `job_vectors` as half
precision numbers next to a hash of the text. Similarities are turned into a scale where an
ordinary ad counts as 0 and the closest one percent as 1, since raw ones all lie close
together. Until most ads have a vector, the title alone decides the kind of work.

The job page shows more than it stores. `matching/evidence.py` goes through the ad's
requirement lines and finds what answers each one: a point in the CV that names the skill, the
years added up from dated jobs, a degree or a language level. `matching/words.py` puts the
parts and limits into sentences. `matching/explain.py` asks a model to put the match in words,
only when someone presses the button, and keeps the answer until the ad or the profile
changes. `llm/grounding.py` checks what the model wrote about the person against the profile
and what it wrote about the job against the ad, and points that say more are left out.

People can call a job a good match or turn it down, which takes it off their lists. They can
also rate a sample of 40 jobs without seeing the scores. `matching/rating.py` picks the sample
and `matching/measure.py` compares the ratings with the scores and with other ways of ranking
the same jobs, among them a second embedding model that's only there for this comparison.

## The agent

`agent/` holds the CareerAssistantAgent. Decision 5 has its tools and the reasons behind them.

```mermaid
flowchart LR
  goal[A goal] --> run[A run]
  run -->|what was said so far| models[Free models in turn]
  models -->|the next call| tools[Up to twelve tools]
  tools -->|what they found| run
  tools -->|a change| person{Yes or no}
  person --> run
  run --> check[Check each sentence]
  check --> answer[Answer with its jobs]
  run --> rows[(agent_runs and agent_steps)]
  rows -->|server-sent events| page[Agent page]
```

| File | What's in it |
| --- | --- |
| `run.py` | one run from the goal to the answer, and its limits |
| `instructions.py` | what the agent is told about its work and about the person |
| `tools.py`, `jobs.py`, `changes.py` | the tools, what they look up and what they may change |
| `links.py` | the job behind a link that the person wrote |
| `applications.py`, `stages.py` | the board as the agent sees it, and updates to it |
| `papers.py` | letters and CV changes, made by the same code as on the application's page |
| `interviews.py` | interviews that the person writes about, and the likely questions for them |
| `desk.py`, `deadline.py` | what a run knows about the person and the jobs, and how long it has |
| `models.py` | the model behind the SDK, which asks ours in turn |
| `answer.py` | the check on what the model wrote |
| `runs.py` | who may start a run, storing its steps, and going on after a yes |
| `check.py` | a trial with a made-up person |

The browser posts a goal to `/agent/runs` and gets a stream back: after every change the whole
run once more, as it stands in the database. A page that was reloaded, or another device, asks
for the same thing every two seconds until the run is over. A yes or no goes to
`/agent/runs/{id}/reply` and answers with a stream too.

What a paused run needs to go on is in `agent_runs.paused`: the state that the SDK writes and
the jobs the agent has seen. When the app itself asked whether to save the jobs in an answer, that
answer is there in place of the state. None of it leaves the server, and it's deleted when the run
is over.
Someone who deletes a chat deletes its runs and steps. Jobs they saved stay on their list, and
letters stay with their application.

While a letter is being written, the step in the run has a line for each part of it: the draft,
what the checks found, the sentences written again. `papers.py` reads them from the letter's own
row. When someone stops the run halfway, the letter is finished first and stays on its page.

## Applications

A job someone saves becomes an application in the stage "saved". From there it goes to applied,
interview and offer, and ends as closed with an outcome: they took the job, they were turned down,
nobody answered, or they withdrew. `applications` has one row for each person and job, with the
stage, the day they applied and the next step. `application_events` has the history: every move,
and the notes they write.

`applications/board.py` holds the rules, and both the API and the agent go through it, so the
history says who did what.

- Going back within ten minutes of a move corrects it, so a card dropped in the wrong column leaves
  no trace. Going on always adds to the history, because that's how someone fills in a job they
  applied to a while ago.
- The day they applied is today unless they say otherwise. It stays when the application moves back
  from an interview, and starts again when they hadn't sent it after all.
- What they planned to do before applying is done once they apply, and so is a step whose day has
  passed when they move on.
- The bookmark on a job takes it off the board only while there's nothing more in it. After that,
  removing it takes a question, because notes would go too.

The best matches leave out every job on the board. The agent's search leaves out the ones they've
applied to.

`applications/nudges.py` finds what slips: a letter or CV that's been ready for two days, one that's
been half done for five, an application without an answer after two weeks, an interview or an offer
with nothing planned, a saved job nobody touched for ten days, and an employer whose jobs they've
turned down three times. Today and the daily email show the three most pressing. "Not now" puts one
off for 3 to 90 days (`put_off`). For an application without an answer the web app has a short message
to the employer ready, which people change, copy or open in their own email.

## Cover letters

A letter belongs to an application. `application_texts` has it with its tone, the person's own words
about the job, what they decided about single sentences, the steps of the writing and one earlier
version. What the checks find isn't stored: `letters/review.py` works it out whenever someone looks, so
a sentence is fine as soon as the profile backs it up.

Writing goes like this (`letters/write.py`):

1. `sources.py` picks up to 5,000 characters of the ad and 6,000 of the profile as numbered lines,
   and marks the must-haves that the profile doesn't show. Name, email, phone number and links stay
   out, also from what the person wrote about the job. So do interests, references and all other
   sections with a heading of their own, which only our checks go by (decision 14).
2. `plan.py` settles what goes in: the work it opens with, what that work and the ad have in common,
   what else they've done, and the one gap to be open about, if there is one. Only rules, no model.
3. A model writes four paragraphs of plain text from this plan, or two when the person wants a short
   letter. The instructions show it two plans of other people and the letters that came of them, in the
   tone that the person picked. For their own tone they also say how the person writes.
4. `review.py` looks up every sentence and finds the lines it rests on. Two checks go over it.
   `claims.py` holds what it says about the person to the profile, and what it says about the employer
   to the ad. `private.py` finds what only the person can know, such as a childhood or a visit to the
   office. `style.py` looks for the phrases that make a letter sound like a machine or like nobody in
   particular.
5. Where only a part of a sentence doesn't hold, `shorter.py` cuts that part: ", so nobody waits" at the
   end, or "and Go" in a list. What's left has to pass every check in its place, and the cut may not take
   a number, a tool or a name along that was fine. A sentence that repeats another one goes as a whole.
6. What no cut puts right goes to a model again, with the reason: first to the one that wrote it, then to
   another one, and there's no third time. A new sentence is kept when it has fewer problems than the old
   one and still says the same thing. One that nothing backs up can also go. The checks from step 4 have
   the last word.
7. What's left is marked. The person says it's true, keeps it, takes it out, or has it written again
   the way they want it. Typos in what they wrote themselves are marked too (`reading/spelling.py`,
   decision 12), with a button for the right word.

`letters/store.py` keeps it all, for the web app and the agent. The writing runs in a task of
its own and stores every step, so the page can be closed. The letter from before stays until the new
one is done, and a change to an approved letter keeps the approved one as the other version. Nobody
can approve a letter while a claim in it is open, and only an approved one can be downloaded.

Someone who wants a choice gets two drafts. The second follows the same plan and begins with something
else: their closest work, or why they want the job. It becomes the letter and the first one the version
before it, so all that's needed for two drafts was there already. `/applications/[id]/compare` shows them
side by side, and `POST /texts/{id}/mix` puts a letter together from paragraphs of both.

The greeting and the goodbye go with the tone and come from code, like what stands at the top. A person
has 8 letters, 12 answers and 40 sentences a day, and two drafts are two letters.

Models write letters in English, whatever the language of the ad. People can write their own in any
language. The checks only know English, so another language gets no marks, and the page says so.

### How someone writes

A letter can have one of five tones or the person's own (decision 19). `voice/` has what's needed for
that, and no model works in it:

| File | What's in it |
| --- | --- |
| `tones.py` | the five tones: what each sounds like, its greeting and goodbye, and six example letters |
| `suggest.py` | which tone suits an ad, and why |
| `measure.py` | what rules count in someone's own texts: sentences, short forms, questions, favourite words |
| `spelling.py` | British or American |
| `passages.py` | the two short passages of their texts that the writer gets to see |
| `voice.py` | what a writing model is told about a tone, whichever it is |
| `writing.py`, `store.py`, `files.py` | what the person chose or put right, and their texts |

`writing_samples` holds up to five texts, without the contact details in them, and `preferences.writing`
what the person said about their own way of writing. `GET /writing` has all of the page "How you write"
in one answer, and each change to it sends the whole answer again.

### What people tell about themselves

`profiles.stories` has up to 20 pieces that no CV has room for, each with a topic: what someone's proud of,
a mistake, what others say about them (decision 22). Rules choose where they go, and the checks take them as
true:

- `letters/stories.py` finds the one that has to do with an ad (`that_fits`) and those that a question is
  about (`that_answer`). `letters/ideas.py` has the pairs that share no word, such as "work closely with
  users" in an ad and "I like to watch people use it".
- The plan of a letter names it as `TOLD`, with the paragraph where it goes. Most letters have none.
- The outline for an interview question shows them as the person's own points, and no model is asked for that.
- Sentences about pay, permits and the first day are taken out before a model reads the rest.

### Questions from application forms

An answer is written, checked and approved like a letter, in the same table. It differs in this:

- `letters/questions.py` knows what only the person can answer: salary, start date, work permit,
  place, how they found the job, and questions about themselves. No model sees those. What the
  person types is the answer, without a check for anything but typos.
- The question counts as the employer's words, so an answer may take them up.
- When a form has room for 500 characters, the model is asked for 70 words, and sentences at the end
  go until it fits.
- A question about a quarrel, a failure, a weakness, plans or hobbies asks the person first, unless
  they've told such a story already (`to_tell_first`). They can keep what they write then for the next
  employer who asks. When something else is missing, the model asks for it instead of writing around it
  (`asks`).
- An approved answer is offered again when another employer asks the same. One that names the
  employer it was for isn't.

## CVs for one job

The CV is the profile without what someone keeps off it (decision 15). `cv/document.py` puts it in the
order employers expect, with studies first for someone who's still a student. For one job it also takes
a list of changes: a text in other words, the same things in another order, an entry this CV does
without, or one that's only on this CV. `application_cvs` has the changes of each application and what
the person said to them. The profile never changes.

Someone who asks for suggestions gets them like this (`cv/tailor.py`):

1. `rules.py` compares the profile with what the ad asks for. The skills it names go first, and
   those that the person has and didn't list join them. In each job the point that answers the ad
   best goes on top, and so does the best project. The rules offer to put on what's off the CV when
   nothing else shows a skill that the ad insists on. When the CV runs past two pages, or past the
   number the person chose, projects and certificates that have nothing to do with the ad can go.
2. A model writes a headline, a summary and up to five lines in other words. A line only counts when
   it brings a skill or a word the ad looks for.
3. The two checks from the letters look at every text. A line of the CV is held to what stands under
   the same job, so a tool from another job can't slip in.
4. What has a problem goes back to a model once, with the reason. If it still has one, it's left out.
5. Some things only the person can tell. Those changes come with a question, such as "Your profile
   lists PostgreSQL, but not here. Did you use it here too?"

`cv/store.py` keeps it all, and like a letter, the work goes on when the page is closed. What someone
accepted or skipped stays when they look again. A line is known by what it says on the profile, so
when it's edited there, a change to it has no place any more and isn't shown.

The page at `/applications/[id]/cv` shows the CV with every change in its place. The files have only
what was accepted. Both come from the same function, so they can't say different things.

A person can look for changes 8 times a day. Without a job, `/profile/cv/pdf` gives the whole profile
as a CV.

A CV that isn't in English only gets the changes from `rules.py`, because a model would write its lines
in English (decision 13).

`GET /profile/cv/noticed` says what a recruiter would miss in the CV, or stumble over
(`cv/noticed.py`). Only rules look at it, and each finding names the field on the profile page where it
can change. Decision 11 has the reasons and the guides they follow. Typos are among the findings
(`cv/typos.py`), and `POST /profile/cv/noticed/correct` puts one right everywhere it stands. Decision 12
says how word lists find them.

## Certificates and other documents

People keep certificates, diplomas, letters of reference and samples of their work here, and Landswell says
which of them a job needs. Decision 21 has the reasons.

```mermaid
flowchart LR
  file[PDF or photos] --> pages[Pages, upright]
  pages -->|a scan| ocr[Tesseract reads the words]
  pages -->|text| rules[Rules: kind, title, issuer, date]
  ocr --> rules
  rules -->|only when they can't tell| model[A small model]
  rules --> facts[Offers for the profile]
  rules --> pack[What goes along with one job]
  ad[The ad] --> pack
  pack --> out[One PDF, a ZIP file, or each by itself]
```

| File in `attachments/` | What's in it |
| --- | --- |
| `kinds.py` | the eight kinds, their words in four languages, and the names of the files |
| `pages.py` | what's on the pages, photos made into a PDF, and copies with a black bar on them |
| `recognise.py`, `words.py`, `dates.py` | what a document is, what it's about, who it's from and when it was written |
| `reader.py` | asks a small model when the rules can't tell |
| `facts.py`, `levels.py` | what it could add to the profile, and what a yes does |
| `asked.py` | which documents an ad asks for, and whether it wants all of it in one file |
| `advice.py` | what goes out, in which order, what's missing and where to get it |
| `pack.py` | the files for one application, with the letter and the CV |
| `service.py` | taking one in, covering, reading it again, deleting |

`documents/ocr.py` reads scans and photos with Tesseract, on the API's own server and within 20 seconds.
Nothing of a scan goes to a model, and neither does a file with an identity code in it
(`documents/identity.py`) or what looks like a letter of reference.

A file with up to 4 MB comes through the API. A bigger one goes from the browser straight to Storage, and
`POST /attachments/arrived` tells the API about it. Files that go out are streamed, because Vercel ends any
other answer after 4.5 MB (`api/files.py`). `applications.pack` holds what the person picked for a job. As
long as it's empty the suggestion counts, and it follows the ad and the documents.

A document gives no facts away for good. `facts_in` compares it with the profile each time someone looks, so
an offer is gone once the profile says the same, and a yes that's taken back brings it up again.

## Interviews

An application can have several interviews, and what someone prepares belongs to the application. So a
second round starts with what the first one left. Decision 18 has the reasons.

| File in `interviews/` | What's in it |
| --- | --- |
| `invitation.py` | reads the day, the time, the place and the people from an invitation |
| `planned.py`, `calendar.py` | the interviews of an application, and the file for a calendar |
| `topics.py`, `duties.py`, `asking.py` | which questions are likely, why, what on the profile helps with each, and what to ask back |
| `wording.py` | a model words the questions, and each is held to the ad and the profile |
| `store.py` | keeps the questions, the notes on them and the practised answers |
| `speech.py` | a recording to words, with Whisper |
| `practice.py`, `coach.py` | the remarks on an answer: what rules can count, and what a model adds |
| `rights.py` | what nobody has to answer, for jobs in Finland |
| `day.py` | what's needed on the day. `typeset/` makes the PDF |

The questions are there within a moment, because rules choose them. The model's words follow a few
seconds later, and if every model is busy, the plain questions stay. When someone adds an interview the
scheduler does the same in the background, so the page is ready before they look
(`get_ready_soon`). Their order follows the kind of interview. When someone has them chosen again, the
ones they've written on, practised or marked stay.

What helps with an answer isn't stored. `outline_of` looks it up each time: the line of the profile that
comes closest, what they told another employer, and what only they can add. The question they were asked
at one employer comes up at the next, with their own notes on it.

When they meet in person, the page lists the documents to take along, and
`GET /applications/{id}/preparation/papers` puts the page for the day, the letter, the CV and those
documents in one PDF to print.

`interviews` holds the days, `interview_preps` how far the preparation is, `interview_questions` the
questions with the notes, and `interview_tries` the answers with their remarks. A recording is in none of
them. The interview itself is one of the things that Today, the board and the daily email show as coming
up (`emails/parts.py`), next to steps and last days to apply.

## How documents get set

Every CV and letter can be downloaded as a PDF, a Word file or LaTeX, and all of them look the way the
person chose at `/documents/design`. Decision 10 has the reasons, and
`api/landswell/typeset/README.md` lists the files.

```mermaid
flowchart LR
  cv[CV or letter] --> paper[Parts in their order]
  design[(preferences.document_design)] --> tex[One LaTeX file]
  paper --> tex
  tex --> pdftex[pdfTeX, twice when the pages need numbers]
  pdftex -->|a page too many| squeeze[A little less space]
  squeeze --> tex
  pdftex --> pdf[PDF]
  pdf --> pictures[Pictures for the preview]
  pdf --> text[What software reads]
  paper --> word[Word file]
```

- A design is a style and what someone changed about it (`typeset/design.py`). It's one per person, a
  column of their preferences, so exports, deletion and copies of the demo take it along.
- `POST /design/preview` sets the person's own CV or letter with choices that aren't saved yet, and
  returns each page as a picture. Somebody without a CV sees the made-up person's.
- `POST /design/reading` takes the text out of the PDF again, with the reader for the CVs that people
  upload, and counts how many skills, jobs and other parts are in it (`typeset/reading.py`). For forms
  that want text instead of a file it returns that as well, with every point in one line
  (`typeset/plain.py`).
- `GET /applications/{id}/pack/pdf` puts the letter, the CV and what goes along in one PDF
  (`typeset/pages.py`). Many forms and emails have room for a single file.
- `PUT /design/signature` keeps a signature for the end of letters, as outlines of the ink
  (`typeset/ink.py`), in a table of its own. The browser makes them, from what someone draws
  (`web/src/lib/ink.ts`) or from a photo of a signature on paper (`web/src/lib/trace.ts`). The photo
  never gets to the API. The outlines go into the PDF as they are, and into Word as a picture.
- Fitting (`typeset/fit.py`) has eight steps, each a little closer than the one before: less space,
  narrower margins, smaller type, and in the last three the skills run on in one paragraph. A CV gets
  the first one that takes no more pages than the person wants, and a letter always tries for one page.
  A last page that's nearly empty is saved without asking, if the first four steps can do it.
- Headings, dates and the names of languages come in the language of the CV or the letter: English,
  Finnish, Swedish or German (`cv/wording.py`, decision 13). A design can ask for another one, and it
  holds what someone calls a part of their CV instead, for each language. `typeset/reading.py` finds
  headings that an employer's software may not know.
- Which jobs, projects and other entries are on the CV isn't part of the design. It's kept with each of
  them on the profile (`cv/entries.py`), and the page has a tick for each.
- `typeset/advice.py` suggests how many pages a CV should have. It looks at how long the CV is, how many
  pages the one they uploaded had, and how long they've worked.
- When a CV is too long for the pages someone wants, or only fits in small type, `POST /design/shorter`
  says what it could do without, and why (`cv/shorter.py`, decision 15). LaTeX tries how many of those have
  to go.
- A design can limit how many skills a CV names. `cv/skills.py` picks them: first those that the job asks
  for, then those that the most jobs, projects and studies show. `typeset/points.py` ends all points the
  same way.
- `GET /applications/{id}/cv/length` counts the pages of the CV for one job. The pages of an application
  ask for it after every change, and show it when it's there.
- pdfTeX comes with the API, because Vercel's servers have no TeX. It gets 20 seconds, an empty folder
  and none of our keys, and it can't start other programs.
- Only Word knows how many pages its file takes. When someone wants a certain number, LaTeX looks for the
  step that leaves a little room on them, because Word's typefaces are wider. `typeset/word.py` has the
  sizes and spaces of every style, and a test compares them with the LaTeX.
- A file is named so that people can send it as it is: `Mira-Lind-CV-Kaarnavene-Labs.pdf`
  (`documents/naming.py`). It has plain letters, numbers and hyphens only, because some forms stumble
  over anything else. A design says whether the employer and the job are in it.
- 300 previews and PDFs a day are plenty for a person, and too few to keep a server busy. A Word file
  can be downloaded even after that.

## The daily round

Once a day the scheduler looks for the few jobs that are worth someone's time (`scout/`), at the hour
they like. The first round comes as soon as they've said which jobs and places they want, so nobody
waits until the next morning. Decision 8 has the reasons.

```mermaid
flowchart LR
  tick[/internal/tick/] -->|whose hour it is| round[Round]
  scores[(matches)] -->|eight at most| round
  round -->|one question| models[Free models in turn]
  models --> check[Check each reason, add what's missing]
  check --> runs[(agent_runs)]
  runs --> today[Today]
  check --> emails[(emails)]
  board[(The board)] -->|dates and next steps| emails
  emails -->|SMTP| inbox[Inbox]
```

1. `candidates.py` takes the open jobs that score 55 or more and that the person hasn't saved, judged or
   been given by a round. A job is new when we found it in the last seven days and the employer listed
   it in the last fourteen. New ones get ten points on top for the order, and older ones need a score
   of 65.
2. `pick.py` asks a model once. It describes each job the way the agent sees it, with what the person
   has for it, and adds what they took up and turned down lately.
3. `check_notes` in `agent/answer.py` goes over the reasons and takes out what the ad and the profile
   don't say. `pick_by_rules` steps in when every model is busy.
4. `notes.py` adds what the person lacks for each job: a language, years or skills. That's arithmetic,
   and models got it wrong too often to leave it to them.
5. `round.py` stores the round as a finished run of the agent, with `scheduled` set, and writes the
   email. New jobs come first in both. `scouted_jobs` remembers who was shown what. A job that others
   were better than twice doesn't come up again.

`alert.py` looks for those who want to hear at once, every hour at most, and only after their first
round. A job counts when we found it in the last day, it was listed this week and it scores what they
asked for, 85 unless they change it. The same question to a model decides.

## Emails

| Email | When it goes out | What's in it |
| --- | --- | --- |
| Welcome | once, after the first sign-in | what to do first: the CV, the jobs, the first picks |
| Daily | in the morning, at the hour they like | the picks, what's planned for today and tomorrow, saved jobs that close soon, the next steps |
| Alert | within the hour | a new job that fits very well |
| Closing | the evening before a saved job closes | what's ready for it and what isn't |
| Interview | the evening before an interview | when and where it is, who's there, what to take along, what to get across, what to ask |
| Week | on Friday afternoon | what the week brought, what's still open, what comes next |

Rules write all of them. A model has a part only in why a job was picked. Without anything to say
there's no email: the daily one needs a pick, a step for today or a last day to apply that's close, and
nobody gets a closing note about a job they've saved that same afternoon. Two more kinds go to whoever
looks after the app: one when something keeps failing, and feedback.

`page.py` turns the same description into HTML and plain text, with tables and inline styles, because
mail programs don't agree on much else. It looks like the app, in both themes. The logo is one picture
for everybody, so it doesn't tell us who has opened an email. A button only opens the app and never
changes anything by itself, because some mail programs open every link to check it.

An email is stored in `emails` before it's sent, under a key such as `daily:<person>:<day>`, so nobody
gets one twice. A task of its own hands it to the mail server and tries again when that's down. After
twelve hours it's old news and stays here. `send.py` tells a refused address, a refused password and a
server out of reach apart, and Settings shows people why nothing came.

People choose the hour and the score in Settings, and each kind that comes back has a switch there. The
link that stops an email carries a token of their own and opens a page with a button. Gmail and others
show a button of their own, which stops that one kind with a single press (RFC 8058). It calls
`/emails/stop/<token>` on the web app's address, which hands it on to the API.

The two emails that Supabase sends, the invitation and the sign-in link, look the same
(`emails/sign_in.py`). They're pasted into its settings, as `docs/deploy.md` says.

People send feedback from their menu, with Ctrl+K or on a page that broke. It goes to `OWNER_EMAIL` with
the page they were on, their browser and the size of its window, and an answer to that email reaches
them (`api/messages.py`, `emails/message.py`). In the demo there's nobody to answer to, so it isn't
offered there. In the code it's called a message, because feedback already is what people say about a
job's score.

## Insights

The Insights page (`insights/`) says what the job market asks of someone, and how their own
applications are going. No model takes part.

`market.py` looks at the jobs within reach: in the person's places and line of work, at their level and
in languages they speak. A skill they lack doesn't put a job out of reach, because those skills are what
the page is about. For each one it has the scorer count again as if they knew it, and tells how many
more strong matches there would be. It does the same for languages. When someone asks the agent what
to learn next, the answer comes from here too.

`progress.py` goes by the history of each application. One that got an interview and then a no counts
as an interview. It also tells how many days employers usually took to answer, and which application
has waited longest.

Each number links to the list of jobs or applications it counts, made by the same rules.

## The demo

Anyone can look around without an account. `/demo` hands out a copy of a made-up person's job search
over the real jobs (`demo/`). Decision 9 has the reasons.

- Mira Lind builds backends in Tampere. Her profile, the employers she wrote to, none of which exist,
  and how far she got with each are in `story.py`, in days counted back from today. The scheduler puts
  it all in place every night (`stage.py`). The real jobs are scored for her like for anyone, and she
  has a daily round. A new version of her story goes in place right away, and her round is made again.
- A visitor gets a copy of all that and a token for it, for a day (`visitors.py`). They can move cards,
  settle a sentence in a letter, change the profile and download everything. There's room for 80 copies.
  When it's full, the oldest one goes, if it has had an hour.
- No model works for a visitor. What the agent does there is a recording of a real run on Mira's search,
  played back step by step (`reel.py`). When they say yes to a list of jobs, those land on their own
  board. `ahead.py` has the recordings made, one at a time and when the models have room. A run that
  should have asked before saving jobs and didn't isn't kept.
- They can watch a letter being written, too (`letter.py`). It's recorded the same way, with the steps
  of `letters/write.py`, and kept only when the checks find nothing in it. Playing it back goes through
  the same code as writing one (`written_by` in `letters/store.py`), so the letter ends up in their copy
  with its checks, and they can edit it, approve it or switch back to the one from before. There are
  twelve recordings: five tones and Mira's own, each with two beginnings. Hers comes from two texts in
  `story.py`.
- Her next interview is always two working days ahead (`days.py`). Models have worded its questions and
  looked at two answers that she practised, once, the way they do it for everybody (`interview.py`). One
  of the two was spoken: a machine reads it out (`scripts/demo_voice.py`), and Whisper writes it down.
- She has four documents: a work certificate with a made-up identity code on it, a course, a letter of
  reference that's a photo, and a sample of her work for an ad that asks for one. They're PDFs in
  `demo/papers/`, made by `scripts/demo_papers.py`, and each says that it's made up.
- Whatever needs a model, a file or an address answers with what to do instead (`not_in_the_demo` in
  `core/auth.py`).

## Someone's own data

In Settings people can download everything we keep about them, or delete their account.

`account/export.py` goes by the tables themselves, so a new table is in the file without anyone having
to think of it. What stays out is named there, such as the vectors and the token that turns emails off.

`account/deletion.py` begins with the files. Only the Storage API can delete those, with the person's own
token. If that fails, nothing else is deleted and they can try again. Then their row in Supabase's own
`auth.users` goes, and with it every row of theirs, because each table points at it. A token is good for
up to an hour longer, so the API also looks up whether the person is still there and answers 401 when
they aren't.

A job that closed 90 days ago is deleted with all we worked out about it, unless it's on someone's board
(`jobs/cleanup.py`). The free database has room for about a year of ads.

## When something goes wrong

A page that breaks says so, and the menu around it still works. A request that ends in an error we
didn't expect gets an answer in the usual form, without any details.

The details go to Sentry, once it has an address (`docs/deploy.md`). By themselves its SDKs would also
collect headers, variables and what was in each request, and here that's people's CVs. So both apps
pick what leaves them: the error, the way through the code that led to it, the kind of page and the
browser (`api/landswell/core/report.py`, `web/src/lib/sentry.ts`). Errors like to quote what they
stumbled over, so what stands in quotes is left out unless it looks like a name in the code. In the
browser Sentry's code loads after the page, and what goes wrong before that waits for it.

Every task keeps its last error, and every call to a model its status. `tasks/trouble.py` goes through
them once a day: boards that haven't been read for a day, tasks that failed for good, models without a
single good answer, a database that's almost full. What it finds goes to `OWNER_EMAIL`, about the same
trouble once a week.

It can't write when the scheduler stands still or the mail server turns it away. So a GitHub workflow
(`.github/workflows/watch.yml`) asks `/health/scheduler`, `/health/emails` and the web app twice a day,
and GitHub tells the owner when one of them says no.

A second workflow (`robot.yml`) opens the demo in a real browser after each deployment and once a day.
It searches, sends the agent off, settles a sentence in a letter, watches one being written, moves a
card and downloads the file with everything in it. It adds a job from an ad and from a page of a made-up
site, and then looks at each page the size of a phone. Anything the browser complains about counts as a
failure too. The script is in `web/e2e`.

The video of the demo is made by a script as well (`web/film`). It walks through the live demo in a
browser and takes one picture after the other. In between it stops the page's clock, so the film runs
smoothly on a slow machine too. Someone starts it by hand on GitHub (`film.yml`) when the app looks
different from the last one. Then `pnpm film:publish` gets the new one ready for the site: a smaller
copy that older phones play too, the still that stands there before it starts, and the picture with a
button that the README and shared links show. The words below the film come from its subtitles.

## Models

`llm/router.py` holds a list of models for each kind of question and tries them in order.
All providers are asked for JSON that follows a schema, and the answer is checked against
it again. Every call is logged in `model_calls` with its status, tokens and time, never its
text. When a provider says how long to wait, the router leaves that model alone until then.
Settings shows what each model did for everyone in the last 24 hours, how much of its free plan
that is, and until when a full one rests (`llm/use.py`).

People can put a model of their own choice at the head of that list, for letters, for their CV, for
interviews and for the agent (`preferences.models`). It's one of the shared ones, or any that
OpenRouter has, through an account of theirs (`model_accounts`):

| File in `api/landswell` | What it does |
| --- | --- |
| `llm/own.py` | what someone has picked, their account, and whom to ask for them |
| `llm/catalog.py` | the models on offer: what a letter costs, how strong each is, who may answer |
| `llm/openrouter.py` | the key to an account, OpenRouter's lists, and what's been used |
| `llm/trouble.py` | why someone's own model had no answer, in words for them |
| `core/sealing.py` | locks the key before it's stored |

In `web/`, `lib/models.ts` leads people to OpenRouter and takes them in again at `/settings/openrouter`,
and `components/models` has the list and the buttons.

Decision 3 explains the choice of models, decision 4 what they do for the scores, decision 6 who writes
letters and who corrects them, decision 16 what happens with pictures, and decision 20 how people pick
their own.

## Limits

Everything runs on free plans, so a few limits keep one person or one script from using them up.

- Everyone gets so many letters, goals for the agent, explanations and so on per day. `db/usage.py`
  has the numbers and counts in the database, and Settings shows what's left.
- One address may ask for 600 things a minute, and one person for 240 (`core/limits.py`). Opening
  every page of the app in a row takes about 40. This is counted in memory, so each server counts on
  its own and starts from nothing.
- One address gets ten copies of the demo an hour, and each copy takes 500 changes.

Vercel's firewall stops a flood before it reaches the API at all: whoever sends more than 2,000
requests in ten minutes has to wait. `docs/deploy.md` says how that's set up.

Neither app can be shown inside another site. Pages load scripts from their own address only, and talk
to nobody but our API, Supabase and Sentry (`web/next.config.ts`). So if something in an ad ever got past
both rounds of cleaning, it couldn't load more code or send anything away.

## What comes later

| Milestone | Adds |
| --- | --- |
| M2 (done) | Job sources: public ATS feeds (Greenhouse, Lever, Ashby, Recruitee, Teamtailor), collected by a task queue in Postgres that Supabase Cron drives every minute |
| M3 (done) | CV upload to Supabase Storage, a profile read from it, what each job asks for, English versions of ads |
| M4 (done) | Matching: a weighted score with limits, pgvector similarity, the evidence behind each score, feedback, and ratings to measure the scores with |
| M5 (done) | The agent: OpenAI Agents SDK over the same models, with every step streamed to the browser, asking before it changes anything |
| M6 (live) | The applications board, cover letters, answers to forms and CV changes for one job, with Word files and PDFs. The agent can use all of it |
| M7 (live) | The daily round, emails and alerts, last days to apply, next steps on Today, and word to the owner when something keeps failing |
| M8 (live) | Insights, the demo, someone's own data, saved searches, adding an employer, limits, error reports, evals in CI and the first page |
| M9 (live) | The film, invitations that ran out, messages to the owner, and what the first testers find |
| M10 (live) | CVs and letters set in LaTeX, in five styles that people can change |

Since then it goes by steps, each with a [milestone on GitHub](https://github.com/theanasuddin/landswell/milestones):

| Step | Adds |
| --- | --- |
| 1 (live) | The name Landswell, new emails, names for files, what search engines need |
| 2 (live) | Any ad from anywhere: a link to any page, its text, a file or a picture |
| 3 (live) | Preparing for an interview: the invitation, likely questions, practice, and a page for the day |
| 4 (live) | Letters that sound like the person who sends them, and a choice of model |
| 5 (live) | Certificates and other documents, which of them to attach, and what people tell about themselves |
| 6 | Knowing the employer before a letter gets written |
| 7 | Every text an application needs: emails, motivation letters, answers to forms |
| 8 | More places that jobs come from |
| 9 | Safer and tougher |
| 10 | Easy to find |

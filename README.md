# CareerPilot

CareerPilot looks for the jobs worth applying to. It reads the job boards of close to 50 employers in
Finland and the rest of Europe every four hours, scores each opening against your CV, and tells you why
it fits or doesn't. When one looks right, it helps you write the application. It's made for software,
data and AI roles.

[Try the demo](https://careerpilot-fi.vercel.app/demo) without an account. You get a copy of a
made-up person's job search over the real jobs, and it's yours for a day. If you'd rather watch,
[the film](https://careerpilot-fi.vercel.app/film) takes 100 seconds. The app itself is by invitation,
because it runs on free plans only.

[![A still from the film: the jobs that CareerPilot picked today, each with its score and why it fits.](web/src/app/film/opengraph-image.jpg)](https://careerpilot-fi.vercel.app/film)

## What it does

You upload a CV, check what the app read from it, and save it as your profile. From then on every job
has a score, made by rules you can look into: what the ad asks for, line by line, and what on your
profile answers it. You decide how much each part counts. No model sets a score, but one can put the
match in words. Filters you use often can stay on the Jobs page under a name, with the number of jobs
that are new in each. If an employer you like is missing, add it by its name.

Once a day the app picks five jobs at most, new ones first, and says why they fit and what you'd lack
for them. The first picks come a minute or two after you've said which jobs and places you want. You
find them on the Today page and in your inbox, with what's coming up and what you've left lying, such as
a letter that's ready or an employer who never answered. A new job that fits very well gets an email of
its own.

You can also give the agent a goal, such as "find new backend jobs in Tampere that don't need Finnish
and shortlist five". It searches, reads the ads, and shows every step as it happens. It asks before it
saves a job, updates an application or changes your preferences.

For a job you like, a model drafts the letter, answers the questions in the form and suggests changes to
your CV. Rules hold every sentence to the ad and your profile. A skill you don't have, a number from
nowhere or "led" where you helped gets a mark, and so does a phrase that sounds like a machine. You
settle what's marked and approve the text. Your salary request and your start date stay yours to answer,
and nothing is ever sent for you.

<picture>
  <source media="(prefers-color-scheme: light)" srcset="docs/images/letter-light.png">
  <img src="docs/images/letter-dark.png" alt="A cover letter in CareerPilot. The sentence &quot;I've led a team of five developers&quot; is underlined, and the app asks whether it's true, because the profile doesn't say so.">
</picture>

LaTeX sets your CV and your letters, in one of five styles. You can change the typeface, the colour, the
spacing, the number of pages, the order of the parts and what their headings say, and a preview of your
own CV follows every choice. When your CV is too long for the pages you want, CareerPilot says what could
go and why, such as a job that ended more than ten years ago. What you take off stays on your profile,
and when an ad asks for something that only an old job shows, the CV for that ad offers to put it back.
If your profile is in Finnish, Swedish or German, so are the headings and dates on your CV. Interests,
references and any other section with a heading of your own can go on it too, and no model gets to read
those. Letters can end with your signature, which you draw or take from a photo. Download everything as a
PDF, for Word, or as LaTeX to change by hand, or take the letter and the CV in one PDF. One more button
shows what an employer's system reads in it, and a list beside your profile says what a recruiter would
miss in it, such as your phone number or what you did in a job. It finds typos too, and one press puts
"recieved" right everywhere.

<picture>
  <source media="(prefers-color-scheme: light)" srcset="docs/images/design-light.png">
  <img src="docs/images/design-dark.png" alt="The page where people choose the design of their documents. Pictures of the five styles, a list of typefaces, and beside them a whole CV in the style Pilot, with thin red lines that fade out.">
</picture>

A board keeps track of your applications, from saved to offer. The Insights page shows what the jobs
within your reach ask for, which skill would bring you more of them, and how long employers take to
answer. In Settings you can download everything the app keeps about you, or delete your account.

## How it's put together

```mermaid
flowchart LR
  you([You]) --> web[Next.js app]
  web --> api[FastAPI service]
  boards[Job boards] -->|every four hours| api
  cron[Supabase Cron] -->|every minute| api
  api <--> db[(Postgres with pgvector)]
  api -->|one question at a time| models[Free models in turn]
  models -->|a draft| rules[Rules hold it to its sources]
  rules --> api
  api -->|once a day| inbox[Your inbox]
```

| Part | What it is | Runs on |
| --- | --- | --- |
| `web/` | Next.js 16 app, the part people use | Vercel (Hobby) |
| `api/` | FastAPI service: data, matching and the agent | Vercel Python function, Dublin |
| Database, sign-in, files | Postgres with pgvector, Supabase Auth, Supabase Storage | Supabase (Free), Ireland |
| Language models | gpt-oss and Qwen, with Gemma for translations | Groq (Free), Cloudflare Workers AI (Free) |

Nothing here costs money. When one model is used up, the next one answers, and when all are, the work
waits. `docs/architecture.md` explains each part, and `docs/deploy.md` walks through setting up
Supabase, GitHub and Vercel.

These are the choices that shaped it, each with the options we turned down:

1. [Run everything on free plans](docs/decisions/0001-zero-cost-stack.md)
2. [Collect jobs from public ATS feeds](docs/decisions/0002-job-collection.md)
3. [Rules read job ads, free models read CVs](docs/decisions/0003-models-and-rules.md)
4. [Arithmetic makes the scores, models compare and explain](docs/decisions/0004-scores.md)
5. [One agent with ten tools, which asks before it changes anything](docs/decisions/0005-agent.md)
6. [Models write letters, rules check them, and the person decides](docs/decisions/0006-letters.md)
7. [A CV for one job is the profile and a list of changes](docs/decisions/0007-cv-changes.md)
8. [The app comes to people once a day, with a few jobs and by email](docs/decisions/0008-daily-round.md)
9. [Anyone can try the app, on a copy of a made-up person's search](docs/decisions/0009-the-demo.md)
10. [LaTeX sets the documents, in a design people choose](docs/decisions/0010-documents-in-latex.md)
11. [Rules say what people would notice in a CV](docs/decisions/0011-what-people-notice.md)
12. [Word lists find the typos](docs/decisions/0012-typos.md)
13. [A CV in Finnish has Finnish headings](docs/decisions/0013-cvs-in-other-languages.md)
14. [People add sections of their own, and no model reads them](docs/decisions/0014-sections-of-ones-own.md)
15. [A CV is a choice from the profile](docs/decisions/0015-what-stays-off-a-cv.md)

## How good are the scores?

I rated 40 jobs without seeing their scores: the ten with the best score, the best few by
each other way of ranking, and random picks from the rest. For each one the app asks if I'd
apply, maybe or not. This is how my answers compare with the score, and with simpler ways to
rank the same 40 jobs:

| Ranked by | I'd apply, of the top ten | Or maybe | Top ten (NDCG) | Pairs in the right order |
| --- | --- | --- | --- | --- |
| The score | 9 | 10 | 95% | 88% |
| The score, without comparing meaning | 9 | 10 | 85% | 86% |
| Comparing meaning only | 7 | 9 | 80% | 76% |
| A keyword search for my titles and skills | 5 | 8 | 60% | 72% |

NDCG is 100% when no other choice or order of ten would suit me better. A coin toss puts half
of the pairs in the right order. Of the 18 jobs the score calls a strong match I'd apply to
15, and of the 12 it calls weak to none.

These are the answers of one person, and I picked the embedding model on the same ratings, so
the numbers will probably drop a little when other people rate their jobs. Everyone who uses
the app can do that at `/jobs/rate` and gets the same report about their own scores.

## How good are the rules?

Rules read each ad for what the job asks for, and rules hold each sentence of a letter to the ad and
the profile. CI measures both with every change, on made-up ads in five languages and made-up letters
whose answers are written by hand:

<!-- evals: summary -->

| What we measure | Now | On the first try |
| --- | --- | --- |
| Answers about ads that are right | 347 of 348 (99%) | 229 of 288 (79%) |
| Ads where we know whether they need Finnish | 29 of 29 (100%) | 20 of 24 (83%) |
| Made-up sentences in letters that get a mark | 51 of 51 (100%) | 34 of 40 (85%) |
| Fine sentences that are left alone | 157 of 159 (98%) | 61 of 70 (87%) |
| Worn-out sentences that get a mark | 9 of 9 (100%) | 6 of 6 (100%) |

<!-- end -->

The first try says more about an ad or a letter they've never seen. Ten real ads, picked at random
and answered by hand first, came to 100 of 120 (83%), with all ten right about Finnish.
`docs/evals.md` has the details and what's still wrong.

## Run it locally

You need Node 24 with pnpm, Python 3.13 with uv, and a Supabase project for sign-in.

```bash
# API
cd api
uv sync
copy .env.example .env        # macOS and Linux: cp .env.example .env
uv run alembic upgrade head
uv run uvicorn careerpilot.main:app --reload --port 8000

# Web app, in a second terminal
cd web
pnpm install
copy .env.example .env.local  # macOS and Linux: cp .env.example .env.local
pnpm dev
```

Then open http://localhost:3000.

Locally nothing calls the scheduler, so run it by hand to fill the Jobs page. Each run
reads the boards that are due, for about 40 seconds:

```bash
cd api
uv run python -m careerpilot.scripts.tick
```

CV reading works without any keys, but then only fills in skills, languages and links. For
the rest, add a Groq or Cloudflare key to `api/.env`.

## Checks

```bash
cd api && uv run ruff check . && uv run ruff format --check . && uv run pyright && uv run pytest
cd api && uv run python -m evals --check
cd web && pnpm lint && pnpm typecheck && pnpm test && pnpm build
```

The API tests that need a database run when `TEST_DATABASE_URL` points at a local
Postgres. Never point it at a Supabase project: the tests empty the tables.

`pnpm e2e` in `web` clicks through the live demo in your own Chrome, the way a visitor would.
GitHub does the same after each deployment and once a day.

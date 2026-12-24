# CareerPilot

A job search agent for software, data and AI roles in Finland and Europe. It collects
openings from public company job feeds, scores each one against your CV and preferences,
explains the score, drafts cover letters in your voice and keeps track of your
applications.

The project is being built in milestones (see `docs/`). Right now you can upload a CV, check
what CareerPilot read from it and save it as your profile. The Jobs page has openings from
the career sites of 47 employers, read every four hours, with the best fit first. Each job
shows how its score is made and what on your profile answers each requirement, and a language
model can put the match in words. You decide how much each part of the score counts. You can
add ads from other sites by link or by pasting them in.

You can also give the agent a goal, such as "find new backend jobs in Tampere that don't need
Finnish and shortlist five". It searches, reads the ads, and shows every step as it happens. It
can also draft a letter for a job, suggest changes to your CV, and tell you which applications
need a follow-up. It asks before it saves a job, updates an application or changes your
preferences, and it never sends anything to anyone.

Jobs you save go on a board, from saved to offer. For each one you can have a cover letter
written. A model drafts it, and rules hold every sentence to the ad and your profile: a skill
you don't have, a number from nowhere or "led" where you helped gets a mark, and so does a phrase
that sounds like a machine. You settle what's marked and approve the letter, and then you can
download it for Word or print it. Questions from the application form get answers the same way, cut
to fit the box. Your salary request and your start date stay yours to answer.

The CV gets ready for each job too. What the ad asks for goes on top, and a model suggests a
headline, a summary and a few clearer lines. Every suggestion stands in its place on the CV, with
what was there before and the reason for it. You say yes or no, or write the line yourself, and
download the result for Word or save it as a PDF. Your profile stays as it is.

Once a day CareerPilot looks through the new jobs for you, picks five at most and says why. You get
them by email and on the Today page, with what's coming up on your board and what you've left lying,
such as a letter that's ready or an employer who never answered. A new job that fits very well gets an
email of its own. You choose the hour, or switch the emails off.

It runs at https://careerpilot-web-chi.vercel.app (invite only). The API answers at
https://careerpilot-api-topaz.vercel.app, with a health check at `/health`.

## How it's put together

| Part | What it is | Runs on |
| --- | --- | --- |
| `web/` | Next.js 16 app, the part people use | Vercel (Hobby) |
| `api/` | FastAPI service: data, matching and the agent | Vercel Python function, Dublin |
| Database, sign-in, files | Postgres with pgvector, Supabase Auth, Supabase Storage | Supabase (Free), Ireland |
| Language models | gpt-oss and Qwen, with Gemma for translations | Groq (Free), Cloudflare Workers AI (Free) |

Everything runs on free plans. `docs/architecture.md` explains how the pieces talk to
each other, `docs/decisions/` records the bigger choices, and `docs/deploy.md` walks
through setting up Supabase, GitHub and Vercel.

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
| Made-up sentences in letters that get a mark | 40 of 40 (100%) | 34 of 40 (85%) |
| Fine sentences that are left alone | 67 of 69 (97%) | 61 of 70 (87%) |
| Worn-out sentences that get a mark | 8 of 8 (100%) | 6 of 6 (100%) |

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

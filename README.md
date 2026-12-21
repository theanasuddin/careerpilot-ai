# CareerPilot

A job search agent for software, data and AI roles in Finland and Europe. It collects
openings from public company job feeds, scores each one against your CV and preferences,
explains the score, drafts cover letters in your voice and keeps track of your
applications.

The project is being built in milestones (see `docs/`). Right now it has sign-in, a
profile and job preferences. Job collection, matching and the agent come next.

It runs at https://careerpilot-web-chi.vercel.app (invite only). The API answers at
https://careerpilot-api-topaz.vercel.app, with a health check at `/health`.

## How it's put together

| Part | What it is | Runs on |
| --- | --- | --- |
| `web/` | Next.js 16 app, the part people use | Vercel (Hobby) |
| `api/` | FastAPI service: data, matching and the agent | Vercel Python function, Dublin |
| Database, sign-in, files | Postgres with pgvector, Supabase Auth, Supabase Storage | Supabase (Free), Ireland |

Everything runs on free plans. `docs/architecture.md` explains how the pieces talk to
each other, `docs/decisions/` records the bigger choices, and `docs/deploy.md` walks
through setting up Supabase, GitHub and Vercel.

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

## Checks

```bash
cd api && uv run ruff check . && uv run ruff format --check . && uv run pyright && uv run pytest
cd web && pnpm lint && pnpm typecheck && pnpm test && pnpm build
```

The API tests that need a database run when `TEST_DATABASE_URL` points at a local
Postgres. Never point it at a Supabase project: the tests empty the tables.

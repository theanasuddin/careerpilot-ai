# CareerPilot API

FastAPI service behind CareerPilot. It runs on Vercel as a Python function and keeps its data in Supabase.

## Run it locally

You need [uv](https://docs.astral.sh/uv/). It installs the right Python for you.

```powershell
cd api
uv sync
copy .env.example .env    # then fill in the values for your Supabase dev project
uv run alembic upgrade head
uv run uvicorn careerpilot.main:app --reload --port 8000
```

Open http://localhost:8000/docs to try the endpoints.

## Checks

```powershell
uv run ruff check .
uv run ruff format --check .
uv run pyright
uv run pytest
```

Database tests skip unless `TEST_DATABASE_URL` points at an empty Postgres database that the tests may wipe. Never point it at a Supabase project.

`./test-in-parts.sh` runs the suite in four parts at once, which takes a third of the time. It needs bash and `psql`, and makes four databases next to that one.

## Layout

| Path | What lives there |
|---|---|
| `app.py` | Entrypoint that Vercel loads |
| `careerpilot/main.py` | Builds the FastAPI app |
| `careerpilot/core/` | Settings, auth, database sessions, error responses |
| `careerpilot/db/` | Tables, data access and migrations |
| `careerpilot/api/` | Routes and request and response models |
| `careerpilot/sources/` | Connectors for the job boards, and cleaning what they send |
| `careerpilot/jobs/` | The watchlist, storing and merging ads, pasted ads |
| `careerpilot/reading/` | Rules that read what an ad asks for |
| `careerpilot/documents/` | CVs that people upload: files, text, redaction and drafts |
| `careerpilot/profile/` | The profile people check and edit |
| `careerpilot/matching/` | Scores, the evidence behind them, and ratings to measure them with |
| `careerpilot/applications/` | The board, and what's next for each application |
| `careerpilot/letters/` | Letters and answers to forms, and the rules that check them |
| `careerpilot/cv/` | The CV for one job, as changes to the profile |
| `careerpilot/typeset/` | CVs and letters as PDF, Word and LaTeX files. It has a README of its own |
| `careerpilot/agent/` | The agent, its tools and its runs |
| `careerpilot/scout/` | The daily round |
| `careerpilot/emails/` | What the app writes to people, and sending it |
| `careerpilot/insights/` | What the ads ask for, and how the applications go |
| `careerpilot/demo/` | The made-up person and the copies visitors get |
| `careerpilot/account/` | Someone's own data, to download or delete |
| `careerpilot/llm/` | Model providers and the router between them |
| `careerpilot/tasks/` | The task queue and the scheduler run |
| `evals/` | Made-up ads and letters that measure the rules |
| `tests/` | pytest suite |

## Migrations

```powershell
uv run alembic revision -m "add jobs table"   # then edit the new file in careerpilot/db/migrations/versions
uv run alembic upgrade head
```

Migrations only add things (tables, columns, indexes), so the running app keeps working while a new version deploys. Remove old columns in a later release.

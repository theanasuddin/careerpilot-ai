# Working on Landswell

It's a personal project, and help is welcome. For a small fix, open a pull request. For anything bigger,
[open an issue](https://github.com/theanasuddin/landswell/issues/new/choose) first, so you don't build
something that wouldn't fit. The [milestones](https://github.com/theanasuddin/landswell/milestones) say
what comes next, and issues marked
[good first issue](https://github.com/theanasuddin/landswell/labels/good%20first%20issue) are a place to
begin. The code is under the [MIT licence](LICENSE), and so is what you add to it.

## Set it up

The [README](README.md#run-it-locally) has the commands. The API's tests need a Postgres of their own with
pgvector. They empty its tables, so never point them at a database with something in it:

```bash
docker run -d --name landswell-tests -p 54329:5432 \
  -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=landswell_test pgvector/pgvector:pg17
export TEST_DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:54329/landswell_test
```

Without `TEST_DATABASE_URL` the tests that need a database are skipped.

## Find your way around

| Where | What's there |
| --- | --- |
| `api/landswell/sources`, `jobs` | Reading job boards, cleaning the ads, finding doubles |
| `api/landswell/reading` | The rules that read ads and CVs |
| `api/landswell/matching` | The score, and the evidence for it |
| `api/landswell/letters`, `cv` | Letters, answers and the CV for one job, and the checks on them |
| `api/landswell/documents`, `attachments` | Files that people add: CVs, certificates, scans, and what goes along with a job |
| `api/landswell/typeset` | Files that we make: designs, LaTeX, Word |
| `api/landswell/agent`, `scout` | The agent, and the picks of the day |
| `api/landswell/llm` | Which model gets which question, and what happens when it's busy |
| `api/landswell/tasks`, `emails` | The queue that the scheduler works through, and what goes out |
| `api/landswell/api` | The routes. `web/openapi.json` is written from them |
| `api/evals` | Made-up ads and letters with answers written by hand |
| `web/src/app`, `components` | The pages and their parts |
| `web/e2e`, `film`, `brand` | The robot that visits the demo, the film, and the pictures |

[The architecture](docs/architecture.md) tells how it all works together. When something looks odd, one of
[the decisions](docs/decisions) probably says why it is the way it is.

## Before you open a pull request

```bash
cd api
uv run ruff check . && uv run ruff format --check . && uv run pyright
./test-in-parts.sh                # the whole suite in about two and a half minutes
uv run python -m evals --check    # what the rules get right, held to the numbers in the docs

cd ../web
pnpm lint && pnpm typecheck && pnpm test && pnpm build
```

CI runs the same. A few changes need another step:

- A route or its data: `uv run python -m landswell.scripts.export_openapi ../web/openapi.json` in `api`,
  then `pnpm gen:api` in `web`.
- A rule that reads ads or checks letters: `uv run python -m evals --write`, and look at what changed.
- A table: a migration that only adds things, because the version before it runs on while the new one
  goes live.
- An email: `uv run python -m landswell.scripts.email_templates` writes the two that Supabase sends.
- The logo or the README's pictures: `pnpm brand` and `pnpm brand:screens`.

## A few habits

- Nothing real in tests, evals and pictures: no CVs, no ads, no people. Mira Lind and her made-up
  employers are there for that.
- Every feature has an answer to "and in the demo?". Visitors get a copy of a job search, and no model
  works for them.
- What a model writes is checked by a rule before anyone sees it, or it says that it isn't.
- A choice that somebody will wonder about gets a page in `docs/decisions`, with what you turned down.
- Words in the app are plain and short: "you", sentence case, no exclamation marks. Say what happened and
  what to do about it.

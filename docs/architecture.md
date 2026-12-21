# Architecture

CareerPilot has two deployable parts and one hosted backend service.

```mermaid
flowchart LR
  browser[Browser] -->|pages| web[Next.js app on Vercel]
  browser -->|JSON, bearer token| api[FastAPI on Vercel, Dublin]
  browser -->|sign-in| auth[Supabase Auth]
  web -->|refresh session cookies| auth
  api -->|SQL over the pooler| db[(Supabase Postgres)]
  api -->|check token signature| jwks[Supabase signing keys]
```

## Web app (`web/`)

Next.js 16 with the App Router. Pages are static shells: the server sends the layout and
loading states, and the browser fetches the signed-in person's data from the API with
TanStack Query. That keeps pages fast and cheap to serve, and leaves one place, the API,
that decides who may see what.

`src/proxy.ts` runs before each app page. It refreshes the Supabase session cookies and
sends signed-out visitors to `/sign-in`. It is a convenience: the API checks the token on
every request whatever the proxy decides.

Sign-in links land on `/auth/confirm`, which handles both Supabase link styles: a
`token_hash` (from our email templates, works in any browser) and a `code` (GitHub
sign-in, same browser only).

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
`api/careerpilot/jobs/watchlist.py` lists the 47 boards CareerPilot follows, and anyone
signed in can add a board by pasting a link to one of its jobs.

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
through queued fetches for up to 40 seconds. Supabase Cron stops waiting after 55. A
failed fetch is retried after 2, 8 and 32 minutes. A board is read again every four hours,
give or take ten percent, so the reads spread out.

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

The Jobs page searches with Postgres full-text search over title, employer, department,
location and ad text, weighted in that order.

## What comes later

| Milestone | Adds |
| --- | --- |
| M2 (done) | Job sources: public ATS feeds (Greenhouse, Lever, Ashby, Recruitee, Teamtailor), collected by a task queue in Postgres that Supabase Cron drives every minute |
| M3 | CV upload to Supabase Storage, skill extraction with Mistral |
| M4 | Matching: hard filters, a weighted score and pgvector similarity, with the evidence shown |
| M5 | The agent: OpenAI Agents SDK over Mistral, streamed to the browser, asking before it changes anything |
| M6 to M9 | Applications board, cover letters, email digests, insights, the public demo and launch |

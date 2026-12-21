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

## What comes later

| Milestone | Adds |
| --- | --- |
| M2 | Job sources: public ATS feeds (Greenhouse, Lever, Ashby, Recruitee, Teamtailor) and pasted ads, collected by a task queue in Postgres that Supabase Cron drives every minute |
| M3 | CV upload to Supabase Storage, skill extraction with Mistral |
| M4 | Matching: hard filters, a weighted score and pgvector similarity, with the evidence shown |
| M5 | The agent: OpenAI Agents SDK over Mistral, streamed to the browser, asking before it changes anything |
| M6 to M9 | Applications board, cover letters, email digests, insights, the public demo and launch |

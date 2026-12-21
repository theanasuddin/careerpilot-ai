# 2. Collect jobs from public ATS feeds

Date: 2026-12-21. Status: accepted.

## Context

CareerPilot needs a steady supply of real openings for software, data and AI roles in
Finland and the rest of Europe, at no cost and without breaking any site's terms. The
background work has to run inside a Vercel function, which stops after 300 seconds, and a
free Supabase project.

## Decision

Read the public job feeds of applicant tracking systems: Greenhouse, Lever, Ashby,
Recruitee and Teamtailor. Employers publish these feeds for job boards to read, they need
no key, and they carry the full ad with structured fields. A watchlist in code names the
boards to follow. People can add more by pasting a link to a job on any of the five.

A `tasks` table in Postgres is the queue. Supabase Cron calls the API every minute through
`pg_net`, sending a secret that only the database and the API know. The API leases tasks
with `FOR UPDATE SKIP LOCKED`, so overlapping runs never take the same one, and retries
failures with backoff.

Only jobs that someone in Europe could take are kept: an office in Europe, or remote work
open to Europe or anywhere. Openings listed once per city are merged into one job.

## Options we turned down

- Scraping LinkedIn, Indeed or company career pages: against their terms, and brittle.
- The Finnish Job Market API (Työmarkkinatori): needs a business ID. Worth adding later.
- Workday, SmartRecruiters and Jobylon: their public endpoints are harder to use or not
  meant for this. Several Finnish employers use Jobylon, so it is a candidate later.
- A queue service such as Upstash or a worker on Render: one more account for a few
  hundred tasks a day, and Render's free tier has no workers.

## Consequences

Coverage depends on which ATS an employer uses. About 30 of the 47 boards are Finnish;
employers on other systems need pasted ads, which come with CV upload in M3. Each board is
read every four hours, so a new job can take up to four hours to appear. Running the tick
every minute costs an estimated one to two of Vercel Hobby's four free CPU hours a month.

# 1. Run everything on free plans

Date: 2026-12-21. Status: accepted. Decision 3 replaced the two model rows.

## Context

CareerPilot is a portfolio project used by its author and a few invited testers. The
budget is zero: no paid plans and no card on file anywhere. It still has to behave like a
real product, with sign-in, a database, background jobs, email and an LLM.

## Decision

| Need | Choice | Free limit that matters |
| --- | --- | --- |
| Web app | Vercel Hobby | 1M function calls a month |
| API | Vercel Hobby, Python function in Dublin | 300 s per call, 4 active CPU hours a month |
| Database, sign-in, files | Supabase Free, Ireland (eu-west-1) | 500 MB database, 1 GB files, pauses after a week without traffic |
| Background work | A task table in Postgres, run by Supabase Cron calling the API every minute | Each run must finish within the function time limit |
| LLM | Mistral free tier through the OpenAI Agents SDK's LiteLLM adapter | About one request a second |
| Fallback for reading job ads | Cloudflare Workers AI | 10,000 neurons a day |
| Email | Gmail SMTP from a dedicated account | 500 messages a day |
| Errors | Sentry Developer, EU data region | 5,000 errors a month |
| CI and migrations | GitHub Actions | About 2,000 minutes a month on a private repo |

Mistral's free tier may train on prompts by default. The account must switch that off
before any CV goes through it.

## Options we turned down

- OpenAI API: no free plan.
- Gemini free tier: its terms limit EEA users to paid services and bar personal data.
- Groq and Cerebras: daily token caps too low, and Cerebras now needs a card.
- Render free: sleeps after 15 minutes and has no free background workers.
- Resend: without a paid domain it only sends to your own address.
- GitHub Actions as the job runner: GitHub's terms forbid using Actions as an app backend.

## Consequences

The app has to stay inside the limits above, so it batches LLM calls, caches job
extractions, and gives each tester a daily quota. Supabase pauses an idle free project
after a week, so the daily job scan also keeps it awake. Moving to paid plans later means
changing settings, not code.

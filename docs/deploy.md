# Deploying

Production runs on the `landswell-prod` Supabase project and two Vercel projects. Do
sections 1 to 5 with the prod project. The `landswell-dev` project is for running the
app on your own computer. For it, do sections 1 and 2 only, with `http://localhost:3000`
as the Site URL.

If you run a copy of your own, put its address in two files first: `SITE` in
`api/landswell/__init__.py` and in `web/src/lib/site.ts`. Links in emails lead there, the API
takes calls from there, and search engines hear that this is where the app lives.

Keys and passwords go straight from Supabase into Vercel or GitHub. Don't paste them into
chat or commit them.

## 1. Supabase

In the Supabase dashboard for the project:

1. Authentication > Sign In / Providers: turn off "Allow new users to sign up". Email
   stays on. People can only get in with an invite.
2. Authentication > URL Configuration:
   - Site URL: the web app's address, `https://landswell.vercel.app` (dev:
     `http://localhost:3000`).
   - Redirect URLs: add `https://landswell.vercel.app/**` (dev: `http://localhost:3000/**`).
3. Authentication > Emails > SMTP Settings: turn on custom SMTP and send from the Gmail
   account you made in step 5 of the setup checklist.
   - Sender email: that Gmail address. Sender name: `Landswell`.
   - Host `smtp.gmail.com`, port `465`.
   - Username: the same Gmail address. Password: its 16-character app password.

   Without this, Supabase only emails members of your Supabase team, two emails an hour,
   so an invite to a tester would never arrive. Supabase also keeps the email templates
   locked until custom SMTP is saved.
4. Authentication > Emails > Templates. Copy the subject and body from
   `docs/email-templates/` into two templates. Their links go to `/auth/confirm` with a
   token hash, so a link opened on another device still signs you in. The bodies are made
   from `api/landswell/emails/sign_in.py`. After a change there, write them again with
   `uv run python -m landswell.scripts.email_templates` and paste them once more.
   - Magic link or OTP: subject "Your Landswell sign-in link", body `magic-link.html`.
   - Invite user: subject "You're invited to Landswell", body `invite.html`.
5. Authentication > Users > Add user > Send invitation: invite yourself. Testers come in
   the same way. The button in the email is good for an hour, and whoever comes later types
   their address on the sign-in page and gets a new link.
6. Project Settings > JWT Keys: check that the project signs tokens with an asymmetric
   key (ECC P-256). New projects do. The API reads the public key from
   `<project URL>/auth/v1/.well-known/jwks.json`.
7. Connect (top of the page) > Connection string. Copy two:
   - Transaction pooler, port 6543. This is `DATABASE_URL` for the API.
   - Session pooler, port 5432. This is `MIGRATION_DATABASE_URL` for migrations.

   Replace `[YOUR-PASSWORD]` with the database password, square brackets included. If
   you've lost the password, Database > Settings > Reset password gives you a new one.

## 2. GitHub: run the migrations

1. Repository Settings > Environments: create `dev` and `prod`.
2. In each, add a secret `MIGRATION_DATABASE_URL` with that environment's session pooler
   string.
3. Actions > Migrate database > Run workflow, pick the environment.

After that, a push to `main` that changes a migration migrates `prod` on its own.

## 3. Vercel: the API

1. Add New > Project, import `theanasuddin/landswell`.
2. Project name `landswell-api`, Root Directory `api`. Vercel detects FastAPI.
3. Environment variables:

   | Name | Value |
   | --- | --- |
   | `ENVIRONMENT` | `production` |
   | `DATABASE_URL` | transaction pooler string, port 6543 |
   | `SUPABASE_URL` | `https://<project-ref>.supabase.co` |
   | `GROQ_API_KEY` | console.groq.com > API Keys. First turn on Zero Data Retention under Settings > Data Controls |
   | `CLOUDFLARE_API_TOKEN` | dash.cloudflare.com > Workers AI > Use REST API > Create a Workers AI API Token |
   | `CLOUDFLARE_ACCOUNT_ID` | the account ID on that same page |
   | `SMTP_USERNAME` | the address of the app's Gmail account, the one from section 1 |
   | `SMTP_PASSWORD` | its app password. Use the one Supabase has, or make another at myaccount.google.com/apppasswords. Spaces in it don't matter |
   | `OWNER_EMAIL` | where people's feedback goes, and where to write when something in the background keeps failing |

   The first three of the last six belong to the models. Without them CVs are read by rules
   only, ads in other languages stay as they are, and scores don't compare the meaning of
   texts. The other three are for emails. Without them nobody gets any, and today's picks are
   only in the app. For another mail provider add `SMTP_HOST` and `SMTP_PORT` (465 or 587;
   Vercel blocks 25). `CORS_ALLOWED_ORIGINS` takes more addresses that may call the API, with
   commas between them. `SEALING_SECRET` locks the keys to people's own OpenRouter accounts. Any
   long random text will do, for example from `openssl rand -base64 32`. Without it the key to Groq
   does the locking, and after a new one everybody has to connect their account again. A new
   variable counts from the next deployment.

4. Deploy, then open `<api address>/health` and `<api address>/health/db`. Both should say
   `ok`.

## 4. Vercel: the web app

1. Add New > Project, import the same repository again.
2. Project name `landswell-web`, Root Directory `web`. Vercel detects Next.js.
3. Environment variables:

   | Name | Value |
   | --- | --- |
   | `NEXT_PUBLIC_SUPABASE_URL` | `https://<project-ref>.supabase.co` |
   | `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | Project Settings > API Keys > publishable key |
   | `NEXT_PUBLIC_API_URL` | the API's address from step 3 |
   | `NEXT_PUBLIC_GITHUB_SIGN_IN` | `false` until the GitHub provider is set up in Supabase |

4. Deploy. Under Settings > Domains, add the address from the top of this page, and let any
   other address lead there with a permanent redirect (308).

## 5. Check it

Open the web app, sign in with the invited address, upload a CV on the Documents page, save
the draft as your profile and fill in Settings. The Today page should tick off all three
setup steps.

## 6. Supabase: switch on the scheduler

Supabase Cron calls the API's `/internal/tick` every minute, and each call fetches the job
boards that are due. The migrations set most of it up: they turn on the `pg_cron` and
`pg_net` extensions, schedule a job called `landswell-tick`, and store a random secret
that the database sends and the API checks. Nobody needs to copy the secret anywhere.

1. SQL Editor, run `select jobname, schedule, active from cron.job;`. You should see
   `landswell-tick`, `* * * * *`, `true`. If the query fails or the row is missing, turn
   on `pg_cron` and `pg_net` under Database > Extensions and run:

   ```sql
   select cron.schedule('landswell-tick', '* * * * *', 'select app.call_tick()');
   ```

2. Point the job at the API. Until this is set, each run does nothing:

   ```sql
   update app.internal_settings
   set value = 'https://landswell-api.vercel.app/internal/tick', updated_at = now()
   where key = 'tick_url';
   ```

3. After two or three minutes, check that runs succeed and jobs arrive:

   ```sql
   select status_code, created from net._http_response order by created desc limit 5;
   select status, count(*) from app.tasks group by status;
   select count(*) from app.jobs where closed_at is null;
   ```

   `status_code` should be 200. The first runs read all 47 boards, which takes about two
   minutes. After that each board is read again every four hours.

To pause the scheduler, set `tick_url` back to `''`. To change the secret, run
`update app.internal_settings set value = replace(gen_random_uuid()::text || gen_random_uuid()::text, '-', '') where key = 'tick_secret';`.

## 7. Check the CV storage and the models

Migration 0003 creates a private Storage bucket for CVs. If the database user wasn't allowed
to do that, the migration only prints a warning, so check:

```sql
select id, public, file_size_limit from storage.buckets where id = 'cvs';
select policyname, cmd from pg_policies where schemaname = 'storage' and tablename = 'objects';
```

You should see one bucket with `public` set to `false` and a limit of 20,971,520 bytes, and three
policies for `cvs`: read, add and delete. Certificates and other documents are in the same bucket.

To see whether every model answers, ask the API to try them all on made-up examples. The chat
models read a CV, those that explain matches also explain two, and the embedding models look
for the closest job. The database sends the secret, so you don't have to look it up:

```sql
select net.http_post(
  url := (select replace(value, '/tick', '/check-models') from app.internal_settings where key = 'tick_url'),
  headers := jsonb_build_object(
    'X-Tick-Secret', (select value from app.internal_settings where key = 'tick_secret')
  ),
  timeout_milliseconds := 120000
);
```

Wait a minute, then read the answer. Each model should have the status `ok` and few or no
mistakes. A sentence that was dropped counts as a mistake, and `said` has everything a model
wrote about the matches:

```sql
select c->>'model' as model, c->>'used_for' as used_for, c->>'status' as status,
       c->>'seconds' as seconds, c->>'mistakes' as mistakes, c->>'error' as error,
       c->>'said' as said
from net._http_response r, jsonb_array_elements(r.content::jsonb) c
where r.content like '[%'
order by r.created desc limit 10;
```

How the models are doing day to day:

```sql
select provider, model, purpose, status, count(*), avg(milliseconds)::int as ms
from app.model_calls where created_at > now() - interval '1 day'
group by 1, 2, 3, 4 order by 1, 2;
```

## 8. Check the scores

The scheduler makes a vector for every ad within a few minutes of reading it, and scores for
everyone with a profile. To see how far it is:

```sql
select model, count(*) from app.job_vectors group by 1;
select count(*) filter (where score >= 75) as strong, count(*) as scored
from app.matches where in_my_places group by user_id;
```

Each model should have about as many vectors as there are open jobs.

## Optional: preview deployments

Only `main` is deployed, because the free plan allows 100 deployments a day and every push makes two.
To have previews of other branches, take `git` out of `web/vercel.json` and `api/vercel.json`. Then, to
let web previews call the API, add `CORS_ALLOWED_ORIGIN_REGEX` to the API project, for example
`https://landswell-web-[a-z0-9-]+-anas-uddins-projects-424c2cce\.vercel\.app`, and add
`https://*-anas-uddins-projects-424c2cce.vercel.app/auth/confirm` to the Supabase Redirect URLs.

## Optional: errors to Sentry

Without this, errors are only in Vercel's logs, and the free plan keeps those for an hour.

1. Make an account at sentry.io with its data in the European Union, and two projects:
   `landswell-web` for Next.js and `landswell-api` for FastAPI. Skip the steps it shows for
   installing anything. The first name stands in `web/next.config.ts` too.
2. Each project has a DSN under Settings > Client Keys. Add them in Vercel for Production, as
   `NEXT_PUBLIC_SENTRY_DSN` in `landswell-web` and as `SENTRY_DSN` in `landswell-api`.
3. Create an organization token under Settings > Auth Tokens, and add it to `landswell-web` as
   `SENTRY_AUTH_TOKEN`. With it, errors from browsers name the line in our code.
4. Change the date on the privacy page, which names Sentry from now on, and deploy both.

To see whether reports arrive, let both apps fail on purpose. The API does when you run this in
Supabase:

```sql
select net.http_post(
  url := (select replace(value, '/tick', '/check-errors') from app.internal_settings where key = 'tick_url'),
  headers := jsonb_build_object(
    'X-Tick-Secret', (select value from app.internal_settings where key = 'tick_secret')
  )
);
```

For the web app, open any page and run `setTimeout(() => { throw new Error("Only a test") })` in the
browser's console. Both should be in Sentry within a minute.

## Optional: a firewall rule

The API turns an address away after 600 requests in a minute. Each of those still counts as a call
on Vercel's free plan, which has a million a month. A rule in Vercel's firewall stops a flood
earlier. The free plan has room for one per project, and the live API has this one.

1. Open the `landswell-api` project > Firewall > Rules > Add Rule, and call it `Floods`.
2. If: Request Path, Starts with, `/`.
3. Then: Rate Limit, Fixed Window, 600 seconds, 2000 requests, by IP address. Leave the action at
   Too Many Requests (429).
4. Add Rule, then Publish. It counts right away, without a new deployment.

## 9. Check the agent

This gives the agent a goal for a made-up person, over the real jobs and with the real models.
The person says yes to everything and is deleted afterwards. A `goal` of `null` is the usual
one, about backend jobs in Tampere. To try a single model add `"model": "Qwen"`, and to have
them think longer `"effort": "medium"`. With `"board": true` they have five applications: two
sent, one at interview and two saved. Use it for goals such as "Draft a letter for the best job
I've saved" and "Which of my applications need a follow-up?".

```sql
select net.http_post(
  url := (select replace(value, '/tick', '/check-agent') from app.internal_settings where key = 'tick_url'),
  body := '{"goal": null}'::jsonb,
  headers := jsonb_build_object(
    'Content-Type', 'application/json',
    'X-Tick-Secret', (select value from app.internal_settings where key = 'tick_secret')
  ),
  timeout_milliseconds := 200000
);
```

Wait for a minute or two, then read how it went, with the number that the first query returned
as the `id`:

```sql
select c->>'status' as status, c->>'seconds' as seconds, c->>'tokens' as tokens,
       c->>'answer' as answer, jsonb_pretty(c->'jobs') as jobs, jsonb_pretty(c->'steps') as steps,
       jsonb_pretty(c->'dropped') as dropped, jsonb_pretty(c->'unanswered') as unanswered
from (select content::jsonb as c from net._http_response where id = 1) as answered;
```

The status should be `done`. `dropped` lists what the model wrote and the check took out, and
`unanswered` the models that were busy or failed on the way.

How people's runs are doing:

```sql
select status, cut_short, count(*), avg(input_tokens + output_tokens)::int as tokens,
       avg(milliseconds)::int as ms
from app.agent_runs where created_at > now() - interval '7 days' group by 1, 2;
```

## 10. Check the letters and CVs

This has the real models write a letter for the same made-up person, to the newest ad that asks for
Python. For another one add its number as `"job_id"`. `"short": true` asks for two paragraphs, and
`"own_words"` is what the person says about the job. With a `"question"` you get an answer to that
instead, no longer than `"max_chars"`. `"model"` and `"effort"` work as in section 9.

```sql
select net.http_post(
  url := (select replace(value, '/tick', '/check-letter') from app.internal_settings where key = 'tick_url'),
  body := '{"job_id": null}'::jsonb,
  headers := jsonb_build_object(
    'Content-Type', 'application/json',
    'X-Tick-Secret', (select value from app.internal_settings where key = 'tick_secret')
  ),
  timeout_milliseconds := 200000
);
```

Half a minute later, read it with the number that the first query returned as the `id`:

```sql
select c->>'job' as job, c->>'seconds' as seconds, c->>'tokens' as tokens, c->>'words' as words,
       c->>'sentences' as sentences, c->>'body' as body, c->>'asks' as asks,
       jsonb_pretty(c->'left') as left_over,
       jsonb_pretty(c->'steps') as steps, jsonb_pretty(c->'unanswered') as unanswered
from (select content::jsonb as c from net._http_response where id = 1) as answered;
```

`left_over` has the sentences with a mark that two more tries couldn't get rid of. One or none is
fine. The steps show what the first draft had.

For the same person's CV, post to `/check-cv`. It takes `"job_id"`, `"model"` and `"effort"`. This
shows what came of it:

```sql
select c->>'job' as job, c->>'seconds' as seconds, c->>'tokens' as tokens,
       jsonb_pretty(c->'changes') as changes, jsonb_pretty(c->'gaps') as gaps,
       jsonb_pretty(c->'steps') as steps, jsonb_pretty(c->'unanswered') as unanswered
from (select content::jsonb as c from net._http_response where id = 1) as answered;
```

Read every change next to its `before`. A new line should say what the old one said, with the ad's
name for it. The last step has the texts that were left out, and why.

## 11. Check the daily picks and the emails

In the app, open Settings > Emails and press "Send me one now". It says at once when the mail
server refuses the name, the password or the address.

The scheduler makes everyone's round at the hour they chose. How the last ones went:

```sql
select r.created_at, r.status, r.models, jsonb_array_length(r.answer->'jobs') as picked,
       r.answer->>'text' as said
from app.agent_runs r where r.scheduled order by r.created_at desc limit 10;
select kind, status, error, created_at, sent_at from app.emails order by created_at desc limit 10;
```

An empty `models` means that every model was busy, and that our own rules picked.

The `kind` says which email it was, and every hour is one on the person's own clock:

| `kind` | When it goes out |
| --- | --- |
| `welcome` | A minute after someone has signed in for the first time. |
| `daily` | At the hour they chose, when there's a pick or something is coming up. |
| `alert` | Within minutes of a new job that scores high enough, from 8:00 to 21:00 and at most every four hours. |
| `closing` | At 17:00 the evening before a job closes that they've saved. |
| `week` | On Fridays at 16:00, when the week had something in it. |
| `owner`, `message` | To `OWNER_EMAIL`: what keeps failing, and what people write to you. |

Settings has a switch for each of the four in the middle. So does the page behind the link at the
bottom of every email, and mail programs can stop a single kind by themselves.

To see what the real models pick for the made-up person of section 9, post to `/check-picks`. It
takes `"model"` and `"effort"`, and works like the other checks:

```sql
select c->>'text' as text, c->>'seconds' as seconds, c->>'tokens' as tokens,
       jsonb_pretty(c->'jobs') as jobs, jsonb_pretty(c->'steps') as steps
from (select content::jsonb as c from net._http_response where id = 1) as answered;
```

## When something fails

Tasks that fail are tried again after 2, 8 and 32 minutes. When something still fails, you hear
about it in one of two ways.

The app writes to `OWNER_EMAIL` itself, once a day at most and about the same trouble once a
week. Mistakes in the code are in Sentry as well, if you've set that up.

| It says | What to do |
| --- | --- |
| We can't read the jobs at an employer | Open their careers page. If they've moved to another job board, change their entry in `api/landswell/jobs/watchlist.py`. If they've no board we can read, take them off the list. |
| An email didn't go out | "Refused the address" is about one person, whose address has probably gone. |
| A model gives no answers | The provider has probably taken it down. Ask `/check-models` (section 7), and change the model in `api/landswell/llm/router.py`. |
| CVs, rounds or looks failed | The error says where. The same moment in the Vercel logs has the rest of it. |
| The database is almost full | Delete jobs that closed long ago, or move to a bigger plan. |

It can't write when the scheduler stands still, or when the mail server turns it away. The
workflow Watch looks at the live app twice a day from outside, and GitHub emails you when it
fails. The failed run shows which of these it was.

`<api address>/health/scheduler` says when the scheduler last got through a run. When that's more
than half an hour ago:

1. Open the project in Supabase. A free project is paused after a week without any use, and the
   page has a button to bring it back.
2. Run `select * from cron.job_run_details order by start_time desc limit 5;` in the SQL editor.
   No rows from the last minutes means the cron job is off. Do section 6 again.
3. Run `select id, status_code, error_msg, created from net._http_response order by id desc limit
   5;`. A 403 means the secret is wrong, a 500 has its reason in the Vercel logs.

`<api address>/health/emails` says why the last email didn't go out. When the name and password
aren't accepted, look for "refused our name and password" in the Vercel logs of the API. The line
has Google's reason, and says so when `SMTP_PASSWORD` isn't an app password. Google may also have
taken an app password back, for example after the account got a new password. Make another one at
https://myaccount.google.com/apppasswords, put it in Vercel, and deploy again.

If you put the app at another address, change it in `.github/workflows/watch.yml` and
`.github/workflows/robot.yml` too. In a public repository GitHub switches such workflows off after
60 days without a commit, and tells you.

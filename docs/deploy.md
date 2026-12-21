# Deploying

Production runs on the `careerpilot-prod` Supabase project and two Vercel projects. Do
sections 1 to 5 with the prod project. The `careerpilot-dev` project is for running the
app on your own computer. For it, do sections 1 and 2 only, with `http://localhost:3000`
as the Site URL.

Keys and passwords go straight from Supabase into Vercel or GitHub. Don't paste them into
chat or commit them.

## 1. Supabase

In the Supabase dashboard for the project:

1. Authentication > Sign In / Providers: turn off "Allow new users to sign up". Email
   stays on. People can only get in with an invite.
2. Authentication > URL Configuration:
   - Site URL: the web app's address, for example `https://careerpilot-web.vercel.app`
     (dev: `http://localhost:3000`).
   - Redirect URLs: add `https://careerpilot-web.vercel.app/**` (dev:
     `http://localhost:3000/**`).
3. Authentication > Emails > SMTP Settings: turn on custom SMTP and send from the Gmail
   account you made in step 5 of the setup checklist.
   - Sender email: that Gmail address. Sender name: `CareerPilot`.
   - Host `smtp.gmail.com`, port `465`.
   - Username: the same Gmail address. Password: its 16-character app password.

   Without this, Supabase only emails members of your Supabase team, two emails an hour,
   so an invite to a tester would never arrive. Supabase also keeps the email templates
   locked until custom SMTP is saved.
4. Authentication > Emails > Templates. Copy the subject and body from
   `docs/email-templates/` into two templates. Their links go to `/auth/confirm` with a
   token hash, so a link opened on another device still signs you in.
   - Magic link or OTP: subject "Your CareerPilot sign-in link", body `magic-link.html`.
   - Invite user: subject "You're invited to CareerPilot", body `invite.html`.
5. Authentication > Users > Add user > Send invitation: invite yourself.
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

1. Add New > Project, import `theanasuddin/careerpilot-ai`.
2. Project name `careerpilot-api`, Root Directory `api`. Vercel detects FastAPI.
3. Environment variables:

   | Name | Value |
   | --- | --- |
   | `ENVIRONMENT` | `production` |
   | `DATABASE_URL` | transaction pooler string, port 6543 |
   | `SUPABASE_URL` | `https://<project-ref>.supabase.co` |
   | `CORS_ALLOWED_ORIGINS` | the web app's address, for example `https://careerpilot-web.vercel.app` |

4. Deploy, then open `<api address>/health` and `<api address>/health/db`. Both should say
   `ok`.

## 4. Vercel: the web app

1. Add New > Project, import the same repository again.
2. Project name `careerpilot-web`, Root Directory `web`. Vercel detects Next.js.
3. Environment variables:

   | Name | Value |
   | --- | --- |
   | `NEXT_PUBLIC_SUPABASE_URL` | `https://<project-ref>.supabase.co` |
   | `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | Project Settings > API Keys > publishable key |
   | `NEXT_PUBLIC_API_URL` | the API's address from step 3 |
   | `NEXT_PUBLIC_GITHUB_SIGN_IN` | `false` until the GitHub provider is set up in Supabase |

4. Deploy. The project page lists the address under Domains. If it differs from the one
   you used above, update the Site URL and Redirect URLs in Supabase and
   `CORS_ALLOWED_ORIGINS` in the API project, then redeploy the API.

## 5. Check it

Open the web app, sign in with the invited address, and fill in Settings. The Today page
should tick off both setup steps.

## Optional: preview deployments

Both projects build a preview for every branch. To let web previews call the API, add
`CORS_ALLOWED_ORIGIN_REGEX` to the API project, for example
`https://careerpilot-web-[a-z0-9-]+-anas-uddins-projects-424c2cce\.vercel\.app`, and add
`https://*-anas-uddins-projects-424c2cce.vercel.app/auth/confirm` to the Supabase Redirect URLs.

# Security

Landswell holds CVs, letters and where people have applied. If you find a way to someone else's, or
anything close to that, please write in private.

[Report it here](https://github.com/theanasuddin/landswell/security/advisories/new). Only the people who
look after the repository can read that page. Say what you did and what came of it. A rough note right
away is better than a perfect one in a week.

There's one version, the live one, and every change to `main` goes there within minutes. So a fix doesn't
have to wait for a release.

## What counts

- Seeing or changing what belongs to another person.
- Getting in without an invitation.
- Something in a job ad, an uploaded file or a design that runs where it shouldn't.
- Getting a model to do something for a person that they haven't said yes to.
- Calling the parts that only our own database may call (`/internal`).

## Please don't

- Try it on other people's accounts. The [demo](https://landswell.vercel.app/demo) gives you a copy of
  your own to try things on, and invited testers have an account.
- Send floods of requests. The app runs on free plans, and a limit that's used up stops it for everybody.

## What's there already

[The architecture](docs/architecture.md) says how sign-in, limits, error reports and the tables work.
Every request is checked for whose it is, the tables are closed to the public data API, pages load
scripts from their own address only, and models never see contact details.

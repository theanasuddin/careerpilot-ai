<p align="center">
  <a href="https://landswell.vercel.app">
    <picture>
      <source media="(prefers-color-scheme: light)" srcset="docs/images/banner-light.png">
      <img src="docs/images/banner-dark.png" width="100%" alt="Landswell. Finds the jobs worth applying to, and helps you write the application.">
    </picture>
  </a>
</p>

<p align="center">
  <a href="https://landswell.vercel.app/demo"><b>Try the demo</b></a> &nbsp;·&nbsp;
  <a href="https://landswell.vercel.app/film">Watch the film</a> &nbsp;·&nbsp;
  <a href="docs/architecture.md">How it works</a> &nbsp;·&nbsp;
  <a href="docs/evals.md">How well it works</a> &nbsp;·&nbsp;
  <a href="https://github.com/theanasuddin/landswell/milestones">What comes next</a>
</p>

<p align="center">
  <a href="https://github.com/theanasuddin/landswell/actions/workflows/ci.yml"><img src="https://github.com/theanasuddin/landswell/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="https://github.com/theanasuddin/landswell/actions/workflows/robot.yml"><img src="https://github.com/theanasuddin/landswell/actions/workflows/robot.yml/badge.svg?branch=main" alt="Robot"></a>
  <a href="https://github.com/theanasuddin/landswell/releases/latest"><img src="https://img.shields.io/github/v/release/theanasuddin/landswell?label=release&color=ff2d2d" alt="Latest release"></a>
  <a href="web"><img src="https://img.shields.io/badge/web-Next.js%2016-0f0f0f" alt="Web app: Next.js 16"></a>
  <a href="api"><img src="https://img.shields.io/badge/api-FastAPI%2C%20Python%203.13-0f0f0f" alt="API: FastAPI on Python 3.13"></a>
</p>

Landswell looks for the jobs worth applying to. It reads the job boards of close to 50 employers in
Finland and the rest of Europe every four hours, scores each opening against your CV, and tells you why
it fits or doesn't. When one looks right, it helps you write the application and get ready for the
interview. It's made for software, data and AI roles.

[The demo](https://landswell.vercel.app/demo) needs no account. You get a copy of a made-up person's
job search over the real jobs, and it's yours for a day. If you'd rather watch,
[the film](https://landswell.vercel.app/film) takes 100 seconds. The app itself is by invitation,
because it runs on free plans only.

You land a job, a good letter lands well, and the coast of Finland still rises out of the sea by almost
a centimetre a year. That's where the name comes from.

## What it does

### Finds jobs, and says why they fit

You upload a CV, check what the app read from it, and save it as your profile. From then on every job
has a score, made by rules you can look into: what the ad asks for, line by line, and what on your
profile answers it. You decide how much each part counts. No model sets a score, but one can put the
match in words. If an employer you like is missing, add it by its name.

You found an ad somewhere else? Give Landswell the link, the text, a PDF or a screenshot. It finds the
title, the employer, the pay and the last day, and you correct what's wrong before the job is in. A
button for your bookmarks bar does the same with the page you have open.

<picture>
  <source media="(prefers-color-scheme: light)" srcset="docs/images/job-light.png">
  <img src="docs/images/job-dark.png" alt="A job in Landswell: Backend Developer (Python) at the made-up Kaarnavene Labs scores 91, a strong match. Beside the ad, bars show what the score is made of, and a card says why the job fits, with the lines it's based on.">
</picture>

You can also give an agent a goal, such as "find new backend jobs in Tampere that don't need Finnish
and shortlist five", or a link to an ad and ask whether it fits you. It searches, reads the ads, and
shows every step as it happens. It asks before it adds or saves a job, updates an application or changes
your preferences.

### Drafts the application, and checks every sentence

For a job you like, a model drafts the letter, answers the questions in the form and suggests changes to
your CV. Rules hold every sentence to the ad and your profile. A skill you don't have, a number from
nowhere or "led" where you helped gets a mark, and so does a phrase that sounds like a machine. You
settle what's marked and approve the text. Your salary request and your start date stay yours to answer.

A letter can be plain, warm, confident, formal or lively, or it can sound like you. For that you paste a
few texts of your own, such as a long email, and see what the app noticed about how you write. Have two
drafts that begin differently, and take the paragraphs you like from each. When the end of a sentence
claims more than your profile does, only that end goes, and every other word stays as it was written.

Free models do the work, and you can pick one yourself. If you'd like a stronger one, connect your own
account at OpenRouter with a button. A letter by one of the strongest costs a few cents there.

<picture>
  <source media="(prefers-color-scheme: light)" srcset="docs/images/letter-light.png">
  <img src="docs/images/letter-dark.png" alt="A cover letter in Landswell. The sentence &quot;I've led a team of five developers&quot; is underlined, and the app asks whether it's true, because the profile doesn't say so.">
</picture>

### Sets your documents in LaTeX

There are five styles. You can change the typeface, the colour, the spacing, the number of pages, the
order of the parts and what their headings say, and a preview of your own CV follows every choice.
Download a PDF, a Word file or the LaTeX itself. The file has a name you can send as it is, such as
`Mira-Lind-CV-Kaarnavene-Labs.pdf`.

When your CV is too long for the pages you want, Landswell says what could go and why. It shows what an
employer's system reads in the file, lists what a recruiter would miss in it, and finds typos. If your
profile is in Finnish, Swedish or German, so are the headings and dates.

<picture>
  <source media="(prefers-color-scheme: light)" srcset="docs/images/design-light.png">
  <img src="docs/images/design-dark.png" alt="The page where people choose the design of their documents. Pictures of the five styles, a list of typefaces, and beside them a whole CV in the style Shoreline, with thin red lines that fade out.">
</picture>

### Packs what the ad asks for

Add your certificates, diplomas, letters of reference and samples of your work, as PDFs or as photos of the
pages. Landswell says what each one is and names it properly, such as
`Mira-Lind-Work-Certificate-Saunavuoro.pdf`. If there's a personal identity code in it, one press puts a black
bar over it. What a document knows and your profile doesn't, such as the month you left or a skill, is yours to
add with a yes.

For each job you see what the ad wants, what to send, and what you could leave out. You get all of it in one
PDF, in a ZIP file or file by file. Scans are read on Landswell's own server, and neither they nor a file with
an identity code ever go to a model.

### Gets you ready for the interview

Paste the invitation, and Landswell reads the day, the time, the place and the people from it. You see
what they're likely to ask about this job, each question with its reason and with what on your profile
answers it. Practise by speaking or typing, and get a few remarks and the question that would come next.
The evening before, an email brings what you need on the day.

Some questions are about you: a mistake, what you're proud of, why this work. What you tell under "More about
you" helps with those, in interviews and on forms, and a letter uses it when it has to do with the job.

### Keeps track, and comes to you

A board has your applications, from saved to offer. Every morning you get an email with the few new jobs
worth your time and what's coming up. A new job that fits very well gets an email of its own, and so
does a saved one that closes tomorrow. On Fridays you can read how your week went.

The Insights page shows what the jobs within your reach ask for, which skill would bring you more of
them, and how long employers take to answer. In Settings you can download everything the app keeps about
you, or delete your account.

## What it won't do

- It never writes to an employer. Every application goes out from you.
- It doesn't make up a past for you. What your CV doesn't say is left out of a letter or marked in it.
- No model decides which job is a good one, and the agent changes nothing without your yes.

## How it's put together

```mermaid
flowchart LR
  you([You]) --> web[Next.js app]
  web --> api[FastAPI service]
  boards[Job boards] -->|every four hours| api
  cron[Supabase Cron] -->|every minute| api
  api <--> db[(Postgres with pgvector)]
  api -->|one question at a time| models[Free models in turn]
  models -->|a draft| rules[Rules hold it to its sources]
  rules --> api
  api -->|once a day| inbox[Your inbox]
```

| Part | What it is | Runs on |
| --- | --- | --- |
| [`web/`](web) | Next.js 16 app, the part people use | Vercel (Hobby) |
| [`api/`](api) | FastAPI service: data, matching, documents and the agent | Vercel Python function, Dublin |
| Database, sign-in, files | Postgres with pgvector, Supabase Auth, Supabase Storage | Supabase (Free), Ireland |
| Language models | gpt-oss and Qwen, with Gemma for translations. People can pick others | Groq (Free), Cloudflare Workers AI (Free), and OpenRouter through people's own accounts |

Nothing here costs money, unless someone picks a paid model for themselves. When one model is used up, the next one answers, and when all are, the work
waits. [The architecture](docs/architecture.md) explains each part, and
[the deployment guide](docs/deploy.md) walks through setting up Supabase, GitHub and Vercel.

<details>
<summary>The choices that shaped it, each with the options we turned down</summary>

1. [Run everything on free plans](docs/decisions/0001-zero-cost-stack.md)
2. [Collect jobs from public ATS feeds](docs/decisions/0002-job-collection.md)
3. [Rules read job ads, free models read CVs](docs/decisions/0003-models-and-rules.md)
4. [Arithmetic makes the scores, models compare and explain](docs/decisions/0004-scores.md)
5. [One agent with twelve tools, which asks before it changes anything](docs/decisions/0005-agent.md)
6. [Models write letters, rules check them, and the person decides](docs/decisions/0006-letters.md)
7. [A CV for one job is the profile and a list of changes](docs/decisions/0007-cv-changes.md)
8. [The app comes to people once a day, with a few jobs and by email](docs/decisions/0008-daily-round.md)
9. [Anyone can try the app, on a copy of a made-up person's search](docs/decisions/0009-the-demo.md)
10. [LaTeX sets the documents, in a design people choose](docs/decisions/0010-documents-in-latex.md)
11. [Rules say what people would notice in a CV](docs/decisions/0011-what-people-notice.md)
12. [Word lists find the typos](docs/decisions/0012-typos.md)
13. [A CV in Finnish has Finnish headings](docs/decisions/0013-cvs-in-other-languages.md)
14. [People add sections of their own, and no model reads them](docs/decisions/0014-sections-of-ones-own.md)
15. [A CV is a choice from the profile](docs/decisions/0015-what-stays-off-a-cv.md)
16. [People bring ads from anywhere, and rules read them](docs/decisions/0016-ads-from-anywhere.md)
17. [Each skill goes by its own name](docs/decisions/0017-one-name-one-skill.md)
18. [Rules choose what to practise for an interview, and a model finds the words](docs/decisions/0018-interviews.md)
19. [Rules measure how someone writes, and a model reads two short passages](docs/decisions/0019-letters-that-sound-like-you.md)
20. [People can pick a model, and pay for a strong one themselves](docs/decisions/0020-people-pick-a-model.md)
21. [Only what a job needs goes along, and scans are read on our own server](docs/decisions/0021-documents-that-go-along.md)
22. [People tell what a CV leaves out, and rules choose when it helps](docs/decisions/0022-stories.md)

</details>

## How good are the scores?

I rated 40 jobs without seeing their scores: the ten with the best score, the best few by
each other way of ranking, and random picks from the rest. For each one the app asks if I'd
apply, maybe or not. This is how my answers compare with the score, and with simpler ways to
rank the same 40 jobs:

| Ranked by | I'd apply, of the top ten | Or maybe | Top ten (NDCG) | Pairs in the right order |
| --- | --- | --- | --- | --- |
| The score | 9 | 10 | 95% | 88% |
| The score, without comparing meaning | 9 | 10 | 85% | 86% |
| Comparing meaning only | 7 | 9 | 80% | 76% |
| A keyword search for my titles and skills | 5 | 8 | 60% | 72% |

NDCG is 100% when no other choice or order of ten would suit me better. A coin toss puts half
of the pairs in the right order. Of the 18 jobs the score calls a strong match I'd apply to
15, and of the 12 it calls weak to none.

These are the answers of one person, and I picked the embedding model on the same ratings, so
the numbers will probably drop a little when other people rate their jobs. Everyone who uses
the app can do that at `/jobs/rate` and gets the same report about their own scores.

## How good are the rules?

Rules read each ad for what the job asks for, and rules hold each sentence of a letter to the ad and
the profile. CI measures both with every change, on made-up ads in five languages and made-up letters
whose answers are written by hand:

<!-- evals: summary -->

| What we measure | Now | On the first try |
| --- | --- | --- |
| Answers about ads that are right | 346 of 348 (99%) | 229 of 288 (79%) |
| Ads where we know whether they need Finnish | 29 of 29 (100%) | 20 of 24 (83%) |
| Made-up sentences in letters that get a mark | 53 of 53 (100%) | 34 of 40 (85%) |
| Fine sentences that are left alone | 159 of 161 (98%) | 61 of 70 (87%) |
| Worn-out sentences that get a mark | 9 of 9 (100%) | 6 of 6 (100%) |

<!-- end -->

The first try says more about an ad or a letter they've never seen. Ten real ads, picked at random
and answered by hand first, came to 100 of 120 (83%), with all ten right about Finnish.
`docs/evals.md` has the details and what's still wrong.

## Run it locally

You need Node 24 with pnpm, Python 3.13 with uv, and a Supabase project for sign-in.

```bash
# API
cd api
uv sync
copy .env.example .env        # macOS and Linux: cp .env.example .env
uv run alembic upgrade head
uv run uvicorn landswell.main:app --reload --port 8000

# Web app, in a second terminal
cd web
pnpm install
copy .env.example .env.local  # macOS and Linux: cp .env.example .env.local
pnpm dev
```

Then open http://localhost:3000. Nothing calls the scheduler on your own computer, so
`uv run python -m landswell.scripts.tick` in `api` fills the Jobs page. Each run reads the boards that
are due, for about 40 seconds.

CV reading works without any keys, but then only fills in skills, languages and links. For the rest, add
a Groq or Cloudflare key to `api/.env`. [CONTRIBUTING.md](CONTRIBUTING.md) has the checks to run before a
change, and how the code is laid out.

## Taking part

Found something wrong, or miss an employer or a job board?
[Open an issue](https://github.com/theanasuddin/landswell/issues/new/choose). Questions and ideas have a
place in [Discussions](https://github.com/theanasuddin/landswell/discussions). If it's about security,
please [write in private](SECURITY.md) first.

## Licence

The code is under the [MIT licence](LICENSE). The TeX programs, the typefaces, the word lists and the
language files for reading scans keep their own, which stand beside them, in
[`api/landswell/typeset`](api/landswell/typeset/README.md),
[`api/landswell/reading/words`](api/landswell/reading/words/README.md) and
[`api/landswell/documents/tessdata`](api/landswell/documents/tessdata/README.md).

Built by [Anas Uddin](https://anas-uddin.vercel.app) in Finland.

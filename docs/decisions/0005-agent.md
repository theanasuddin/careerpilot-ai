# 5. One agent with twelve tools, which asks before it changes anything

Date: 2026-12-22. Status: accepted. The four tools for applications came later the same day, the one for
links on 2026-12-25, and the one for interviews on 2026-12-26.

## Context

People should be able to say what they want in their own words, such as "find new backend
jobs in Tampere that don't need Finnish and shortlist five" or "draft a letter for the best job
I've saved", and watch how the app gets there. That takes several steps: search, look again with
other words, read the ads, choose. Every step of an agent sends all earlier steps to the model
again, and the free models take 8,000 tokens a minute each. A run of four to six questions comes
to 6,000 to 18,000.

## Decision

One agent, built with the OpenAI Agents SDK, has twelve tools and can do nothing else:

| Tool | What it does |
| --- | --- |
| `search_jobs` | searches the open jobs the way the Jobs page does, and returns a short table |
| `read_jobs` | reads up to five ads next to the profile |
| `skill_gaps` | counts which missing skills the ads ask for, and what each would change |
| `read_profile` | returns the profile without name and contact details |
| `list_applications` | returns the board: how each application stands, and what's next |
| `draft_cover_letter` | has a letter written for one job |
| `suggest_cv_changes` | has the CV compared with the ad of one job |
| `prepare_interview` | has the likely questions put together for an interview, or reads the ones that are there |
| `add_job` | opens a link that the person wrote, and adds the job behind it |
| `save_jobs` | puts jobs on the person's list, with a note on each |
| `update_application` | writes down that they applied, have an interview or heard no, and what they do next |
| `change_preferences` | changes places, job titles, ways of working and hidden employers |

The last four wait for a yes. The run stops there and stores what it needs to go on, so the
answer can come days later and from another device. The person sees exactly what would change
and can tick only some of the jobs. No tool takes SQL or a web address, and none of them sends
anything to anyone.

A link is opened by its number: `add_job` says which of the links in the person's own words it means.
So an ad can't send the agent to another page, and nothing about the person can leave with an
address. The page is opened the way it is when they add a job by hand (decision 16), and they see
the title, the employer and the rest before they say yes. A job that's here already takes no yes.
Without a link in the goal the agent doesn't have this tool at all, so it costs nothing then.

An interview goes on the board with `update_application`. Rules read the day, the time, the place and the
people from what the person wrote, the way they read an invitation that's pasted (decision 18), and the
model says which application it's for and which day it understood. When the two don't say the same, the
agent has to look again. The question before the yes shows all of it: "Technical interview, on Thu 10
January at 13:00, on Microsoft Teams, with Petra Salo". When there are several times on offer, the next
step is to choose one.

`prepare_interview` is only there when there's an interview ahead or the person talks of one, so it costs
nothing otherwise. The agent hears the first eight questions and what on the profile answers each. It
never hears what the person has written down or practised, or which questions are about pay and permits.

A letter needs no yes before it's written, because it stays a draft until the person approves it
on the application's page. Every suggestion for the CV waits for its own yes there too. The agent
doesn't write either of them. It names the job, and the code behind the buttons on that page does
the rest, with the same checks and the same share per day (decisions 6 and 7). What a person said
about the job goes along word for word, and only if they really said it.

What people watch is what happened. A tool writes the title and the result of its step, and
the model only adds its reason in one sentence.

Each question goes to the first model on the list with room for it: gpt-oss-120b on Groq, then
Qwen on Groq, then gpt-oss-120b on Cloudflare. They speak the same format, so one carries on
where another stopped. When they're all busy for more than half a minute the run ends early,
and our own rules answer from the jobs it had found by then.

An answer is checked before anyone reads it. It can only name jobs that a tool returned in
this run or in the question before. Each sentence about a job is held to the ad and to the
profile as in decision 4, and the rest of the answer to what the tools said. What it says about
an application is held to the board, and what it says it did to the steps that are done. "I
updated your application" stays only if that happened, and "I sent your application" never does.
A sentence that says more is left out, and a job with nothing left gets a note from our rules. So does
a job that the answer only names in passing, because without a card there'd be no way to it.

A small model reads the goal while the agent begins. It decides whether the goal has anything to do
with work, so a request for a recipe costs one short question and gets one sentence back. It also
names what the person asked for: a job from their link, jobs on their list, a letter, changes to the
CV, questions for an interview, an update.

Models take shortcuts. If an answer recommends an ad that the agent hasn't read, or if the person
asked for one of those things and the agent hasn't tried, it's sent back once. The same goes for
the first try at saving a job that's a weak match, because "shortlist five" doesn't mean any five.
Now and then there's no room left to send it back, or it forgets the list again. Then the app asks
whether to save the jobs that the answer names. A yes or no to that costs no further question to a
model, unless there's a comment with it.

A run may ask nine questions, use about 45,000 tokens and take 150 seconds. Writing a letter takes
as long as a whole search, so that time doesn't count, up to 260 seconds in all. Our server stops
after 300. The last question comes without tools, so the run ends in an answer. Someone who says
yes or no gets at least four more questions and a new 150 seconds, enough for "no, only remote
ones". Each person has ten runs a day, and one at a time.

## Options we turned down

- Several agents that hand work to each other: every hand-over is another question, with all
  of the context again. One agent with twelve tools gets by without.
- The claim check and the style check as tools, which was our first plan: a model could skip them.
  The code that writes a letter always runs both.
- A loop of our own instead of the SDK: asking a model again is easy, but stopping for a yes and
  going on days later isn't, and the SDK does that well.
- A tool that reads the job boards during a run: the scheduler reads all of them every four
  hours, so people would wait for jobs that are there already.
- Streaming the answer word by word: it's checked as a whole first. The steps stream instead,
  and those take most of the time.
- The SDK's own tracing: it sends every question to OpenAI, and those hold parts of people's
  profiles. The steps are in our database with their model, tokens and time.

## Consequences

The first tries took 4 to 23 seconds on Groq's best model, 37 on Qwen and 100 on Cloudflare.

The instructions and ten tools take about 2,700 tokens of every question. With six tools it was
1,700. That's the price of each new tool, so the next one has to be worth it. The two that came last take
about 200 each, and only come along with a link or an interview.

A run works inside the request that started it, because a serverless function stops with its
last request. Closing the page doesn't stop the run: the function works on until it's over,
and the page reads the rest from the database. A run whose server went away is called failed
after three quiet minutes.

The check compares words, not meaning. Now and then it takes out a sentence that was true.

When a tool's description changes, the agent may choose differently in ways no unit test shows.
`POST /internal/check-agent` gives it a goal for a made-up person over the real jobs, with a few
applications on their board if you like. It returns every step, what the model wrote and what was
left out. Use it after such a change.

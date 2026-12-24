# 8. The app comes to people once a day, with a few jobs and by email

Date: 2026-12-23. Status: accepted.

## Context

A job search takes months, and nobody opens the same page every morning for that long. So the app has
to come to them, with something that's worth reading. An email with thirty openings goes the way of
all the others.

There are about 1,400 open jobs, and the free models answer about 100 questions a day each. A run of
the agent takes four to six of them. Ten people with a run every morning would leave hardly any for
the rest of the day.

## Decision

At the hour someone likes, which is 7:00 unless they change it, the scheduler makes a round for them:

1. The scores find eight jobs at most, two of them per employer. Jobs that the person has saved,
   judged or been shown stay out. New ones go first, and one that's been open for longer has to fit
   better.
2. A model gets one question: which of these are worth this person's time today, and why? It hears what
   they took up and turned down lately. It can name five, or none.
3. Every reason is held to the ad and the profile, like the agent's answers (decision 5). A pick for
   which nobody can say what the person has done for it is dropped.

When no model has time, the round waits for one, up to an hour and twice at most. After that our own
rules pick the best three on paper and say which requirements they meet.

A round is stored as a finished run of the agent. Its steps are there to see, and "Ask about these"
goes on in the same chat, where the agent knows which jobs are meant.

The email has the picks, what's planned on the board for today and tomorrow, saved jobs that close
soon, and what's been left lying. It only goes out when there's a pick, a step for today or a last day
to apply that's close. Four things on the board and one in the feedback count as left lying: a letter
or CV that's ready or half done, an application nobody answered, an interview with nothing planned, a
saved job nobody touched, and an employer whose jobs they keep turning down. Rules find those. At most
three show, and "Not now" sends each away for a while.

A job that scores 85 or more can't always wait until morning. When it was listed this week and a model
agrees, it gets an email of its own, between 8 and 21 and four hours apart.

Emails leave through a Gmail account that belongs to the app. Each one is stored first and sent by a
task of its own, so a mail server that's down costs nothing but time.

## What the first emails taught us

Added on 2026-12-24, after the first email that came by itself.

- It said that one of four jobs was new, but not which one. New jobs come first now, with a mark.
- The model said "you lack explicit experience" of a skill for one job, and nothing about the years
  that another one asks for. What someone lacks is arithmetic, so rules write that sentence now. The
  model keeps the two it's good at: what the work is, and what the person has done that comes closest.
- Someone who set up their profile in the evening heard nothing until the next morning. The first round
  comes within a minute or two of saying which jobs and places they want.

## Options we turned down

- A run of the agent for everyone every morning. The scores have done its searching already, and it
  would cost five times as many questions.
- No model at all. The scores compare skills, years and titles. They don't know that one "software
  engineer" sells software and another one writes it.
- Reminders as a list of their own, with a tool for the agent. Every application has a next step with a
  day already, and that's where people look.
- A tool that lets the agent send emails. Nothing it does should leave the app.
- An email service. On their free plans they write to other people only from a domain of your own, and
  we don't have one (decision 1).

## What it means

- Gmail takes 500 emails a day, which is plenty for testers. More people need a domain and a service.
- On a day when the models are used up, the reasons are plain: "You meet 5 of its 6 skill
  requirements."
- People who don't open the app for a week and have the email switched off get no rounds. They cost
  questions that nobody reads.
- The link that stops the emails works without signing in, but only after a press on a button. Mail
  programs open links by themselves to check them.
- When the mail server turns the app away, nobody gets an email that says so. A GitHub workflow looks
  at the app from outside twice a day, and GitHub writes to whoever looks after it.
- `POST /internal/check-picks` has the real models pick for a made-up person. Run it after every change
  to the prompt or the models (section 11 of `docs/deploy.md`).

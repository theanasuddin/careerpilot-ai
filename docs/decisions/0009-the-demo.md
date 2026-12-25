# 9. Anyone can try the app, on a copy of a made-up person's search

Date: 2026-12-24. Status: accepted.

## Context

Landswell is by invitation, because the free models answer about 100 questions a day each and the
free database holds 500 MB. But someone who gets the link from a friend, or finds it on a portfolio,
should see what the app does before they ask for an invitation. An empty account shows little: the app
gets interesting once there's a profile, scores, a letter and applications that are two weeks old.

So the demo needs a person with a history. It can't be a real one. And the jobs should be real,
because made-up ads would prove nothing about the scores.

## Decision

`/demo` gives every visitor a copy of Mira Lind's job search, for a day.

- Mira is made up, and so is every employer she wrote to. What we say about a real employer has to be
  true, so real ones appear only with their own ads and scores. Her dates count back from today, so an
  application is always two weeks old, and her next interview always two working days ahead.
- The copy is stored like anyone's data. The demo is the app itself, with the same pages, the same API
  and the same checks. Visitors can move cards, settle the one sentence in her letter that nobody can
  back up, change the profile and see the scores change.
- No model works for a visitor. What the agent does is a recording of a real run on Mira's search,
  played back with its steps and its question. So is the letter that they can watch being written, for
  one of her jobs. The rest of what models wrote is there already, such as the questions for her interview
  and the remarks on two answers she has practised, one of them spoken. Whoever asks for something new is
  told why it needs an account.
- The copy is gone after a day, or when they leave. We don't ask who they are.

The token for a copy isn't one of Supabase's. It opens that copy and nothing else.

## Options we turned down

- One demo account for everyone, put back every night. Two visitors at a time would move each other's
  cards, and someone would write something on the board for the next one to read.
- A demo that nobody can change anything in. Moving a card and settling a sentence is what shows how the
  app works.
- A demo in the browser alone, with made-up answers in place of the API. That's a second app to keep up
  with the first, and it would drift.
- Letting visitors ask the models. Ten curious people would use up the day for everyone who's looking
  for a job.
- Accounts for all. That needs a domain and an email service for the sign-in links, and more room at the
  models than the free plans have.
- A video. It's planned as well, but nobody can try things on in it.

## What it means

- Every new part of the app needs an answer to "and in the demo?". `not_in_the_demo` says so in one
  line where it can't work.
- A copy takes about half a megabyte, so there's room for 80 at a time. One address gets ten an hour,
  and each copy takes 500 changes.
- The recordings get old. A new one is made when the story changes, after a week, and every day for the
  questions about her applications and her interview, because their answers name days. Until the models
  have made it, the last one plays, or the goal isn't offered.
- The letter is written again when the instructions for letters change, when a new check finds something
  in it, or after a month. We only keep one that the checks have nothing to say about, by the model that
  writes most people's letters. So visitors see one of the better ones, and the checks are the same that
  everyone's letters go through.
- The letter took a model about three seconds. That's too fast to read along, so it plays slower, and
  the page says so.
- It's the best test we have. A robot clicks through the live demo after each deployment and once a day,
  without an account or a password anywhere.

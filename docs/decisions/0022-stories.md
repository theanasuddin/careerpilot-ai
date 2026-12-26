# 22. People tell what a CV leaves out, and rules choose when it helps

Date: 2026-12-26. Status: accepted.

## Context

"Why do you want to work here?" "Tell us about a mistake." "What do you do when you don't work?" A profile
made from a CV has no answer to any of these. A model that's asked anyway makes one up, and it's the same one
for everybody: passionate, curious, a team player.

Letters have the same gap. They say what someone has done, and rarely why they'd like this job more than the
one next to it. Whoever has grown up beside a harbour and writes to a company that makes software for harbours
should say so. Until now the app couldn't know.

## Decision

The profile has a card called "More about you". It holds up to 20 short pieces, each about one of twelve
things: what someone's proud of, how they got into this work, a mistake and what came of it, what others say
about them, and so on. Every one has a line about what to tell and an example by a made-up person.

A piece gets there in four ways: people write it on that card, they keep an answer they've given to a form,
they keep one from practising for an interview, or they take a sentence that a former manager wrote in a
certificate.

Rules choose where one goes:

- To an answer on a form, up to three that the question is about. "What would your colleagues say about you?"
  gets what others say, and "Describe a conflict" gets the disagreement.
- To a letter, one at most, and only when it has to do with the job. Six of the twelve kinds can be a reason to
  want a job. A mistake can't. A piece fits when it's about the employer's field, when it says what someone
  likes and the ad offers that, or when the two share words that few ads have.
- To the outline for an interview question, as the person's own words. No model is asked for that.
- To the agent, as part of the profile.

The checks on letters take every sentence of it as true. Sentences about pay, permits or the first day never go
to a model, as everywhere else.

None of it goes on a CV, and no score depends on it.

## What we looked at

- 150 real ads against made-up people with three pieces each. Rules bring one up for 25 of the ads. The first
  version did it for nearly all of them, because "team", "learn" and "build" are in every ad. Now a word that
  every ad has doesn't count, and a field such as health or shipping counts only when the lines about the job
  name it at least twice.
- What forms ask for. The twelve things are those that questions on application forms and in interviews come
  back to.

## Options we turned down

- Asking a model which piece fits an ad. It finds a link between any two things, and a letter that ties a summer
  at a harbour to a bank's cloud platform is worse than one without it.
- One big field for everything. Nobody knows where to begin, and rules couldn't tell a mistake from a hobby.
- A chat that interviews people about themselves. It would need a model for what a line and an example do.
- Letting it count for the score. A score has to come from what an employer would see on the CV.

## What it means

- The card starts out empty, and everything works without it. A question that the profile can't answer asks for
  the story first, and offers to keep it.
- A story that nobody asked about may never be used. The card says for each kind whether letters use it or
  whether it waits for a question.
- It's personal, so the export has it, deleting the account deletes it, and the privacy page says who reads it.

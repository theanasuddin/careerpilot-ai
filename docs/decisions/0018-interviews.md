# 18. Rules choose what to practise for an interview, and a model finds the words

Date: 2026-12-26. Status: accepted.

## Context

An invitation to an interview comes with a few days' notice. By then the app knows the ad, the profile,
the letter that went out and what the person answered in the form, and until now it did nothing with
that. So people look up the fifty most common interview questions, and few of those have to do with the
job.

A model that's asked for likely questions writes ten that would suit any job. It also asks about tools
that neither the ad nor the CV mentions, and it finds every answer great.

## Decision

Each application has a page for its interviews.

People paste the invitation, and rules read it, in English, Finnish, Swedish or German: the day and the
time, or the times to choose from, how long it takes, the place or the link, and who'll be there. They
see all of it before it's stored, and can type it in as well. From then on the interview is in the list
of what's next on Today, in a file for their calendar and in an email the evening before.

Rules choose the questions too. Up to three come from what the ad wants done, two are about skills that
both sides have, two about what's missing, two ask for a story, and then there are those that everyone
hears. Each says why it's there, with the line of the ad. Below it is what the profile has for an
answer. That's looked up whenever the page opens, so it changes with the profile. Where the profile has
nothing, the page says so, and what helps instead.

A model only words them for this job and this person. What it writes is held to the ad and the profile
like a sentence of a letter (decision 6), and where it doesn't hold up, the plain question stays.

People practise by typing an answer or saying it. Rules count how long it takes to say, how often it's
"we" and how often "I", whether it tells how the story ended, and which tools the profile doesn't have.
They also know a few things to keep: a result with a number, a sentence that fits no other employer, a
plain no with a plan to learn. A model quotes what a listener would remember, names one thing to do
differently, and asks what would come next. That makes a few remarks. There's no grade and no praise.

A recording goes to our server, from there to Whisper, and is gone once the words are back. Browsers
can write down speech as well, but Chrome sends it to Google for that, Firefox can't do it on a phone,
and we couldn't say where a voice goes. With one way for everyone we can.

For the day itself there's one page: when and where, who they'll meet, three things to get across, and
what to ask. It's also a PDF, set in the design of their CV.

For a job in Finland the page says what nobody has to answer, and that employers have to name the pay
beforehand from 2027 on, both with their source. Rules differ elsewhere, so it says nothing there.

No model gets the names of the people that someone will meet, or what they've written down for
themselves. Questions about pay, the first day and permits stay away from models with their answers,
spoken ones included. What someone tells the agent goes to its model the way they've written it, like
everything they write there.

## What we looked at

- 339 open jobs in software and data, next to one made-up profile: 12 or 13 questions for most of them,
  7 at least and 15 at most. All but a few ads gave three questions about the work itself. For 435 of
  the 513 questions about a skill the profile had a line to answer with.
- A [study with 19 people](https://arxiv.org/html/2410.05570v2) who practised with a model: what helped
  all of them was the next question. Remarks helped more than grades, and too many of them put people
  off. A model that liked everything annoyed them.

## Options we turned down

- Questions made up by a model. They sound good, and nobody can say why they're there.
- A grade for each answer. How an interviewer takes it depends on much that the app doesn't hear.
- A whole interview with a voice that talks back. It takes a question to a model for every sentence, and
  what helps most is saying the same answer again, better. The page asks one question, then the one that
  follows from the answer.
- Keeping recordings so that people can listen to themselves. A voice says more about someone than the
  app has to know.
- Reading invitations from the mailbox. That takes the right to read every email someone gets.
- Questions that others have posted about an employer. Those are other people's texts, and often years
  old. But what someone was asked at one employer comes along to the next, if they wrote it down.

## Consequences

- One person gets eight preparations, 40 practised answers and 30 recordings a day. The free plan at
  Groq takes two hours of speech a day from everybody together, and then Cloudflare takes over.
- The notes for Finland have to be looked after, because laws change. One of them has a date in it.
- We don't know yet how many of the questions come up. People can tick the ones they were asked, for
  their own next round. With enough interviews that would be a number to put here.

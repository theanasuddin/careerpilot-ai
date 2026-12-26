# 19. Rules measure how someone writes, and a model reads two short passages

Date: 2026-12-26. Status: accepted.

## Context

The letters were true, and they all sounded like the same person: plain, friendly, short sentences.
That suits most ads. A university gets letters that are more formal than that, and somebody who writes
long sentences to their friends doesn't recognise themselves in them.

An employer who reads forty letters on a Monday notices the ones that sound alike. And whoever has a
letter in their own voice can talk like it in the interview.

## Decision

A letter has a tone. There are five: plain, warm, confident, formal and lively. Each has a sentence or
two about the same piece of work, so people can tell them apart, and six example letters, of which the
writing model gets to see two at a time. The thirty letters are part of the code, and tests hold them to
the same checks as any other letter. Rules say which tone suits an ad. They look at the employer, the
title and how the ad itself is written: a university or a ministry gets "formal", a job in sales
"confident", an ad with five exclamation marks "lively". They say why, and the person picks.

The sixth tone is the person's own. They paste or upload up to five texts that they wrote for any
reason, such as a long email. Rules count in them:

- how long the sentences are, and how much that varies
- short forms such as "I'm": always, now and then or never
- sentences that begin with "And" or "But", questions, exclamation marks and dashes
- small words that come up more often than with most people, such as "quite"
- British or American spelling, and how they greet and say goodbye

The page "How you write" shows what came of it. People can put each of it right, and go back to what we
found. The writing model gets these findings as instructions, with two passages of 40 to 110 words so that
it can hear them. That's all it ever gets of the texts. The rules choose passages with no numbers, few
names and as much "I" as possible, and people can pick others. Email addresses, phone numbers and links
are gone before anything is stored.

What's in the passages must not end up in a letter. The checks from decision 6 see to that: whatever
isn't on the profile gets a mark, and so does a run of words from the passage.

Some habits that the style check marks are fine when they're the person's own. Somebody who uses
exclamation marks can have one. A claim that nothing backs up is marked in every tone.

People can have two drafts. The second begins differently: with their closest work in place of what the
employer does, or with why they want the job, if they've said so. Both stand side by side on a page of
their own, and people take one or a paragraph from each. The rest of the letter has the same plan, so the
paragraphs go together. When two of them tell about the same work, the page says so.

Before the person sees a draft, another model reads it the way the employer would, with the ad beside it.
It names three sentences at most that lose it: too vague, could be by anyone, unclear. It says what's
missing, and the writer tries once more with that. The rules come last, so nothing gets in that way that
isn't true.

## What we looked at

- A [study of everyday writers](https://arxiv.org/html/2509.14543v1): with examples of someone's own
  writing, models come a good deal closer to their style than with a description. More than two examples
  add little. Picking those that are closest to the topic makes it worse.
- What [Aalto University](https://www.aalto.fi/en/student-guide/cover-letter) tells its students: strict
  formality matters less than it used to, personality and concrete examples count, and recruiters notice
  copies and AI.
- Programs that claim to find AI texts took 61% of essays by people who had learned English as a second
  language [for a machine's](https://arxiv.org/abs/2304.02819). So we don't promise that a letter gets past
  one, and we don't check letters with one either. What helps is that it's theirs: their words about the
  job, their work, and their way to say it.
- 1,396 real ads from company job boards. The rules suggest the plain tone for 830 of them, "confident"
  for 422 (senior roles and sales), "lively" for 93, "warm" for 47 and "formal" for 4. Universities and
  public employers don't use these boards, so made-up ads test how the rules treat those.

## Options we turned down

- Giving a model all the texts. It takes tokens, two passages do as well, and an old email has other
  people in it.
- Asking a model to describe how someone writes. It says "professional yet approachable" about everyone.
  Counting gives numbers that people can look at and put right.
- A scale from formal to casual. Nobody knows what 7 out of 10 sounds like. An example shows it.
- Two drafts from the same instructions. They have other words in the same places, and that's no choice.
- A model as the judge of whether a letter is true. The reader may only say what it didn't understand
  (decision 6 has the reasons).
- Learning from every correction without a word. People should see what the app thinks of their style.

## What it means

- With fewer than 120 words or eight sentences there's nothing to measure, and the page says how much is
  missing.
- All of it is about English. A text in another language is turned away with that reason, because
  nobody's "I'm" or "quite" can be counted in Finnish.
- A person's own tone has their usual greeting. A letter to a court may need another one, and the form for
  a letter has all tones.
- Two drafts count as two letters of the eight a day.
- In the demo, Mira has two texts of her own, and the letter to Kaarnavene Labs is recorded in all six
  tones with both beginnings. That's twelve recordings, made one after the other after a deployment that
  changes a prompt. The robot can print all of them in its log, so a change to a prompt can be read in
  every tone.

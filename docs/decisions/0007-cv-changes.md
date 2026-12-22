# 7. A CV for one job is the profile and a list of changes

Date: 2026-12-22. Status: accepted.

## Context

The advice on CVs is the same everywhere: get it ready for each job, put what the ad asks for on top,
and keep it to a page or two. Few people do it, because it takes an hour for every job.

A model can rewrite a whole CV in half a minute. Then every line sounds alike, some of them claim
things that never happened, and the person sits in an interview and has to explain a CV they didn't
write.

## Decision

The CV for a job is the profile plus a list of changes, and the person decides about each one. It's
shown in its place on the CV, before and after, with the reason and the lines of the ad behind it.
They can take it, keep what they had, or write their own. "Use all" leaves out the changes that ask
them something.

Rules do whatever needs no judgement about words: the order of skills, points and projects, skills
the person has and forgot to list, and what to leave out of a long CV. They can't make anything up,
they cost nothing, and they work when every free model is busy.

A model writes a headline, a summary and five lines at most. Most lines are fine as they are, and a
line in other words is only worth a look when it says something the ad looks for. The checks from
decision 6 hold every text to the profile. They're stricter with lines: "Built pipelines in Kafka"
under a job that never mentions Kafka turns into a question, even when Kafka is on the list of
skills.

What the ad asks for and the profile doesn't show stands next to the CV. It's never added.

There's one plain layout, for Word and for paper. It has what employers' systems can read: one
column, standard headings, real bullets, months and years, contact details in the text.

## Options we turned down

- Rewriting the whole CV: see above.
- Storing a finished CV for each job. It would go stale with the next edit of the profile. A change
  that no longer fits is just not shown.
- A choice of designs. Two columns and skill bars look nice and get lost in the employer's system.
  Whoever wants a design can copy the texts into it.
- Putting missing keywords on the CV, in white text or in plain sight. It's a lie, and it comes up in
  the first interview.

## What it means

- The number of pages is an estimate from counting lines and letters. For 20 CVs between one and
  three pages it matched both the Word file and Chrome's PDF.
- The Word file and the print page are two pieces of code with the same parts. Change them together.
- `POST /internal/check-cv` gets a made-up person's CV ready with the real models (section 10 of
  `docs/deploy.md`). Run it after every change to the prompts or the models.

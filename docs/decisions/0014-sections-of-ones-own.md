# 14. People add sections of their own, and no model reads them

Date: 2026-12-24. Status: accepted.

## Context

A profile had jobs, projects, studies, certificates, publications, volunteering, skills and languages.
Interests, references, military service and a driving licence had no place in it. CareerPilot left them
out when it read a CV, and whoever wanted them had to type them into the Word file each time.

The guides for Finland leave most of this to the person. [Aalto University](https://www.aalto.fi/en/student-guide/writing-a-cv)
and the [University of Turku](https://sites.utu.fi/rekry/en/cv/) would name only interests that matter for
the job. Both want one to three people as references, asked beforehand, and with a way to reach them.
Aalto and [TEK](https://www.tek.fi/sites/default/files/attachments/_tek-lehti_cv-havainnollistus_eng.pdf)
find "available on request" enough.

## Decision

A profile has room for eight sections with a heading of their own, and each has up to 15 lines. They
stand at the end of a CV unless someone moves them, and any of them can stay out of the CV for one job.
The form for references says to ask people first, and that "Available on request" will do.

No model gets to see them. References are other people, with names and phone numbers, and they never
signed up for this. An interest can give away someone's faith or politics. And none of it says how well
a job fits, so no score depends on it either.

When someone uploads a CV, rules on our server look for headings such as "Interests", "Suosittelijat",
"Värnplikt" and "Führerschein", in the four languages we have words for (decision 13). What stands under
them is taken out before a model reads the rest. The draft gets better that way, too, because a model
can't take military service for a job any more, or the board game Go for a skill. The page where people
check the draft shows what the rules found and the lines it came from. Nothing is saved before that.

The rules leave a section alone when it doesn't look like what its heading says. Consultants list
customers under "References", and on German CVs "Referenzen" are often projects. So references only
count when the lines name a person or say "on request".

A heading that we know comes in the language of the others on the CV, so "Interests" becomes
"Harrastukset" on one in Finnish. Any other heading stays as someone typed it.

## Options we turned down

- One more kind of entry, next to jobs and projects. Everything that reads entries would have to leave
  these out, and a single place that forgets it would send somebody's phone number to a model. They have
  a column to themselves instead.
- A model that sorts them. It would also know the headings that our rules don't. But it would have to
  read them for that.
- "References available on request" on every CV. It takes up a line, and Aalto says that it can stay out.
- A line about it on the list of what people notice (decision 11). A CV can do without them.

## What it means

- `documents/own_sections.py` finds them in a CV. A new heading goes into `own` in `cv/wording.py`.
- A section whose heading we don't know still goes to the model with the rest of the text. The model is
  told to leave out what has no place, and the privacy page says which sections stay with us.
- `letters/sources.py` has them in `whole_profile`, which our own checks go by, so a letter may mention a
  hobby without a mark. They must never get into `profile`, which is what a model reads. A test looks for
  them in everything that's sent.
- Awards and short courses stay with the certificates, where they have a date and an issuer.

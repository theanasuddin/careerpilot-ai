# 12. Word lists find the typos

Date: 2026-12-24. Status: accepted.

## Context

[Aalto University](https://www.aalto.fi/en/student-guide/writing-a-cv) and
[Metropolia](https://opiskelijan.metropolia.fi/en/working-life/career-guide/tips-and-tools-for-job-searching/how-to-create-an-effective-cv-for-finnish-job-market)
both tell people to check the spelling of their CV before they send it. In CareerPilot a typo costs
more than a good impression, because a skill called "Kuberntes" matches no job that asks for Kubernetes.

A spell checker for everyone doubts "Terraform", "Metropolia" and half of the other names in a CV. After
ten of those, nobody reads on.

## Decision

Rules and word lists find typos, on our own server. To doubt a word that's right is worse than to miss
one that's wrong. So a word is a typo only if none of our lists has it, and a word that everybody uses is
one slip away: two letters that changed places, one too many, one missing or a wrong one.

- Whatever has a capital inside a sentence is a name, unless it's nearly the name of a skill.
- At the start of a sentence a word may be a name too, so there only the likeliest slips count. In
  titles, some 200 typical words such as "engineer" and "university" are held to more.
- The employers, schools, towns and projects on the profile are right, whatever they look like.
- Only English gets checked. A CV, a letter or a line that's mostly in another language stays out of it.

A typo in the profile stands on the list "What people notice" (decision 11), with the line it's in. One
in a letter or an answer has a wavy line under it. Both come with a button that says what was probably
meant. On the profile it corrects the word everywhere, and in a letter what someone said about the
sentence still counts. Any word can stay as it is.

It finds 84% of 39,000 known misspellings of everyday words. In 1,348 job ads with 1.2 million words it
found 20 real mistakes, and doubted five right words, all in lines that weren't in English. Of 8,690
names of tools, brands and languages it doubts seven when they stand among someone's skills, such as
"Moove".

## Options we turned down

- A model. It would find more, but use up the free questions of the day, take seconds instead of
  milliseconds, and say something else each time. The CV would also have to go to it once more.
- LanguageTool or Hunspell. LanguageTool is a Java server, and none of our free plans runs one.
  Hunspell knows what's in its dictionary, and names of tools aren't.
- The browser's own check. It marks names as well, it goes by the language someone set in their browser,
  and it only works while they're typing.
- Correcting typos without asking. A word may be right for a reason we don't know.

## What it means

- `reading/spelling.py` has the rules, and `reading/words/README.md` says where the lists come from and
  how to make them again. When a right word gets doubted, it belongs in `field.txt`.
- `cv/typos.py` looks at a whole profile, and `letters/review.py` at a letter or an answer.
- Typos in Finnish or Swedish stay where they are.

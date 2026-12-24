# 15. A CV is a choice from the profile

Date: 2026-12-25. Status: accepted.

## Context

Whatever stood on the profile stood on the CV. Someone could leave an old job in a shop out of the CV for
one application, and it came back with the next one. To be rid of it for good they had to take it off
the profile, and then the matches and the letters didn't know about it either.

The guides for Finland all say to choose.
[Job Market Finland](https://tyomarkkinatori.fi/uutiset/kolme-vinkkia-ansioluettelon-tayttamiseen-2026)
writes that a CV doesn't have to tell everything, and the
[University of Turku](https://sites.utu.fi/rekry/en/cv/) would pick what matters for the role.
[Aalto University](https://www.aalto.fi/en/student-guide/writing-a-cv) would leave out what has nothing to
do with the job, as long as there's no gap.

## Decision

The profile has everything, and the CV has what someone picks from it. On the design page each job,
project, degree and section of their own has a tick, right beside the preview. The years stand next to
it, because what's old is the first to go. The profile page marks what isn't on the CV.

What's off the CV still counts for matches, because the person did do it. A letter may mention it too,
since it can be the one thing that an ad asks for. Both pages say so.

For some jobs it belongs on the CV after all. When an ad insists on a skill that only something off the
CV shows, the CV for that job offers it, with the reason and the line of the ad. It goes on that CV and
on no other. The rest of what's off the CV is listed below the sheet and takes one press.

A gap that this leaves is a gap like any other on the list of what people notice (decision 11).

A new CV that someone uploads takes the place of the profile. What they kept off the old one stays,
because the new one couldn't have it.

## Options we turned down

- A part of the design, next to the order of the sections. That would be a list of titles, and a typo
  that gets corrected in one of them would put the job back on the CV. As a part of the entry it's
  still there after a correction, in the export, and in every copy of the demo.
- Several CVs with a name each, such as one for backend and one for data. Every one of them has to be
  kept up to date, and the CV for a job already puts first what that job asks for.
- Old jobs that go by themselves. The one in the shop may be what an ad for a cash register system is
  looking for. When a CV gets too long, the page suggests to take something off it and leads to the
  ticks.
- Ticks for single skills. A design can limit how many a CV names, and then picks them for each job
  (decision 11).

## What it means

- `profile_items.on_cv` says it for an entry, and `on_cv` in `profiles.own_sections` for a section.
- `cv/document.py` decides what's on a CV, and everything that shows or reads one asks it. A model that
  words a CV only gets what's on it.
- No score depends on it, so `PUT /profile/cv/entries/{key}` leaves `profiles.updated_at` as it is.
  Otherwise every tick would have all matches worked out again.
- In the list of changes for one job, `put_on` is the counterpart of `left_out`. The first is for
  something that's off the CV, the second for something that's on it.

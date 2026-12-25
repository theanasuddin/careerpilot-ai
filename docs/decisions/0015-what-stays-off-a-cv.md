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
do with the job, as long as there's no gap. Its
[guide for 2026](https://www.aalto.fi/sites/default/files/2026-02/Looking-for-Work-Finland-AI_02-26.pdf)
advises to keep a long version with everything in it, and to make a short one for each job.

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

When a CV is too long for the pages someone wants, or only fits in small type, the page says what could
go and why. One press takes it all off, and another puts it back. Fixed rules pick it, in this order:

1. References that only say they're available on request.
2. Jobs that ended more than ten years ago and lasted less than three. Projects, certificates,
   publications and volunteering without a skill that jobs within reach often ask for. The oldest go
   first.
3. Interests.
4. School, for someone with a degree.
5. Older projects with skills that the rest of the CV shows as well.

The ten years are from [Duunitori](https://duunitori.fi/tyoelama/turhat-tiedot-cv), a Finnish job board.
It would keep a job that lasted for years, because that shows commitment, and leave out interests that
have nothing to do with the work. We added some limits. The last two jobs and projects always stay, no
job goes from between two others, and neither does a job that alone shows a skill in demand. LaTeX then
tries how many have to go, and the page names no more than those.

A new CV that someone uploads takes the place of the profile. What they kept off the old one stays,
because the new one couldn't have it.

## Options we turned down

- A part of the design, next to the order of the sections. That would be a list of titles, and a typo
  that gets corrected in one of them would put the job back on the CV. As a part of the entry it's
  still there after a correction, in the export, and in every copy of the demo.
- Several CVs with a name each, such as one for backend and one for data. Every one of them has to be
  kept up to date, and the CV for a job already puts first what that job asks for.
- Old jobs that go by themselves. The one in the shop may be what an ad for a cash register system is
  looking for. The page suggests what could go, and the person decides.
- A model that picks what goes. It would use up some of the free tokens of the day, and it might pick
  something else the next time. A rule gives the same answer twice, with a reason that someone can
  check.
- Ticks for single skills. A design can limit how many a CV names, and then picks them for each job
  (decision 11).

## What it means

- `profile_items.on_cv` says it for an entry, and `on_cv` in `profiles.own_sections` for a section.
- `cv/document.py` decides what's on a CV, and everything that shows or reads one asks it. A model that
  words a CV only gets what's on it.
- No score depends on it, so `PUT /profile/cv/entries` leaves `profiles.updated_at` as it is. Otherwise
  every tick would have all matches worked out again.
- `POST /design/shorter` says what could go. `often_asked` in `insights/market.py` knows the skills in
  demand, which at least 3% of the jobs within reach ask for. `cv/shorter.py` has the rules, and `enough`
  in `typeset/fit.py` looks for the fewest that have to go. All of it takes about a second and counts as
  one preview.
- In the list of changes for one job, `put_on` is the counterpart of `left_out`. The first is for
  something that's off the CV, the second for something that's on it.

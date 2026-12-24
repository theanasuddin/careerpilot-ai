# 10. LaTeX sets the documents, in a design people choose

Date: 2026-12-24. Status: accepted. It replaces the one layout of decision 7.

## Context

CVs and letters had one plain layout, and two pieces of code for it: one made a Word file, and one
made a page that the browser printed. The PDF was only as good as the browser. Chrome, Safari and
Firefox each break lines and pages their own way, and some put a date in the corner.

Everybody's CV looked the same, too. Many people in software and research know what a CV set in LaTeX
looks like, with its even lines and real small capitals, and they want theirs to look like that. They
also want it to look like theirs.

## Decision

pdfTeX runs in the API. The folder `api/careerpilot/typeset/tex` has the program and the 400 files our
documents open, 27 MB in all. A CV or a letter takes 0.1 to 0.3 seconds, so there's no queue and
nothing to wait for.

There are five styles. Classic is the default: the name in the middle, small capitals, thin lines and
Latin Modern. Pilot looks like CareerPilot itself. Every style has one column, standard headings and
real text in reading order, because an employer's system reads it before a person does. A test has our
own CV reader go over each of them, and it has to find the name, the links, every skill and both
languages.

People change what matters to them: the typeface, the colour, the size of the text, spacing, margins,
headings, lines, the order of the parts, and how many pages a CV may take. Only what they change is
stored, and the rest comes from the style. One design counts for everything they send, so a letter goes
with its CV.

Our headings are the usual ones, such as "Work experience" and "Certificates". Someone may like
"Experience" or "Certifications & awards" better, so each can say something else, in up to 40
characters. That counts for one language: whoever switches to Finnish headings gets ours in Finnish,
without their own English ones in between. Employers' software finds the parts of a CV by their
headings, and the makers of one such program [warn of "nonstandard
headers"](https://developer.textkernel.com/tx-platform/v9/resume-parser/overview/parser-output/). So
the page names a heading that has none of the usual words in it, such as "What I bring", and leaves the
choice to the person.

The preview is the PDF itself, as pictures. Nothing imitates it in HTML, so it can't look different from
the file.

A CV takes as many pages as it needs, unless someone sets a limit of one, two or three. Then the type
gets smaller and closer, the margins get narrower, and at last the skills run on in one paragraph. It
stops at a size that's still easy to read, and when that isn't enough, the page says so. A last page
with only a few lines on it is saved without asking, and a letter always tries for one page.

The design page suggests how many pages would suit someone, says why, and has a button for it. We
suggest one page to people whose own CV had one, who have worked for less than five years, or whose CV
is only a little longer than a page. Whoever has more than two gets the advice to stay at two. That's
what [Job Market Finland](https://tyomarkkinatori.fi/en/personal-customers/search-for-work/tips-for-finding-a-job),
[Aalto University](https://www.aalto.fi/en/student-guide/writing-a-cv) and the
[University of Turku](https://sites.utu.fi/rekry/en/cv/) tell people.

Word files follow the design as closely as Word can, because some forms ask for one. They keep to the
number of pages as well: they get the step that leaves 8% of the pages free in LaTeX, which was enough
for 250 made-up CVs and letters in all styles and ten of the typefaces. The LaTeX can be downloaded,
too. It's one file, and it works on Overleaf.

A letter can end with a real signature. People draw it once, or pick a photo of one on paper, and see
it in their letter at once. We keep outlines of the ink instead of a picture. They're sharp at any size,
take 10 KB, and leave nothing of the paper around them. Finding the ink in a photo takes half a second
in the browser, so the photo stays there. It has to cope with shadows, pale pens, lined paper and the
edge of a table, and tests have made-up photos with some of those.

Many employers' systems take the text out of a PDF and never see how it looks. Nobody has to take our
word for it that ours comes through: "What software reads" shows the text that our own CV reader finds
in their PDF, and says which parts are missing something. In 330 made-up documents, in all styles and
typefaces, nothing was. The same page copies a CV as plain text, for forms that want that.

## Options we turned down

- A service that compiles LaTeX. Someone's CV would leave our servers.
- A browser on the server that prints HTML. It's many times larger, and slower to start.
- XeTeX or LuaTeX. They take any OpenType typeface, but they're larger and slower, and good typefaces
  come for pdfTeX too.
- Typst. It's small and fast, but few people could change the file by hand yet.
- Two columns, icons, photos and bars for skills. Text gets lost in employers' systems.
- A box for one's own LaTeX. It's a programming language, and it would run on our server. Whoever wants
  that takes the file along.

## What it means

- `typeset/tex` is made by a script. Make it again when a style needs a package or a typeface that isn't
  in it, and after a change to `HEAD` in `tex.py`. `api/careerpilot/typeset/README.md` says how, where
  everything comes from, and under which licences.
- What people write is never a command. `words.py` turns every sign that means something to LaTeX into
  the sign itself, pdfTeX can't start programs, and it runs in an empty folder without our keys.
- The typefaces have Latin letters only. A sign they don't have is left out, and the page says which one.
- `paper.py` decides what goes on paper, for LaTeX and for Word. A new part goes there first.
- `reading.py` has the words that tell one part of a CV from another. `HEADING` in `documents/points.py`
  is for CVs that people upload, and only fits a line that's nothing but a heading.
- Only LaTeX knows how many pages a CV takes, so whatever says it has to set the CV in type first. The
  suggestions for one job go by an estimate for the Classic style, because they try out one change after
  the other.

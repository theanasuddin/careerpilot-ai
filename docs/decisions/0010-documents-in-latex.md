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
headings, lines, the order of the parts, and whether it has to fit on one page. Only what they change is
stored, and the rest comes from the style. One design counts for everything they send, so a letter goes
with its CV.

The preview is the PDF itself, as pictures. Nothing imitates it in HTML, so it can't look different from
the file.

A document gets a little less space or slightly smaller type when that saves a page, down to a limit
that's still easy to read. The page says when it did that.

Word files follow the design as closely as Word can, because some forms ask for one. The LaTeX can be
downloaded as well. It's one file, and it works on Overleaf.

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
- The number of pages on the page of a CV is still an estimate, made for the Classic style. The design
  page knows the real one.

# 13. A CV in Finnish has Finnish headings

Date: 2026-12-24. Status: accepted.

## Context

Aalto University has its guide to CVs in Finnish and in Swedish, because people here write theirs in
both. CareerPilot put "Work experience", "Aug 2024 – Present" and "Finnish (native)" on those CVs all
the same. A letter in Finnish had "Application for" above it, and the Word file told Word that all of
it was English.

The checks and the suggestions only knew English as well. In a letter in German, where every noun has
a capital, the check took the nouns for names and doubted nearly every sentence.

## Decision

Whatever CareerPilot writes on a CV or a letter itself comes in the language of the rest: headings,
dates, the names of languages, kinds of skills, page numbers, the line above a letter, and what the
file is called. We have the words for Finnish, Swedish and German. All other languages get the English
ones. What someone wrote is never translated.

The words and the dates follow the guides of these countries:

| Language | A job that goes on | From |
|---|---|---|
| Finnish | 8/2024 – | [Aalto](https://www.aalto.fi/fi/opiskelijan-opas/ansioluettelo), [TEK](https://www.tek.fi/sites/default/files/attachments/tek-lehti_cv-havainnollistus_2026.pdf) |
| Swedish | 8/2024 – | [Aalto](https://www.aalto.fi/sv/studentguide/meritforteckning), [Unionen](https://www.unionen.se/sites/default/files/files/CV-mall%20exempel.pdf), [Sveriges Ingenjörer](https://www.sverigesingenjorer.se/globalassets/dokument/formaner/cv_exempel.pdf) |
| German | 08/2024 – heute | [Bundesagentur für Arbeit](https://www.arbeitsagentur.de/vor-ort/datei/bewerbungskompass2026_ba286720.pdf), [Karrierebibel](https://karrierebibel.de/lebenslauf/) |

Small words such as "ja", "och" and "und" tell the language, and so do the verbs that points begin
with. We tried it on pieces of 50 words from real job ads. It was right about all the Finnish and
Swedish ones, 99.8% of the English ones and 93% of the German ones, some of which are half in English.
It never took Danish for Swedish. Someone who wants English headings on a CV in Finnish picks them on
the design page, under "Headings in". A letter goes by its own text.

These languages write words as one that English keeps apart, and our documents never cut a word in two.
With two straight edges that leaves gaps. In the Classic style, 10 of 226 lines in Finnish had spaces at
least twice as wide as they should be, 5 of 217 in German, 2 of 242 in Swedish and none of 250 in
English. So the right edge isn't straight in these languages, unless someone switches that on.

What only knows English keeps out of the rest:

- A letter in another language gets no marks. The page says that the checks only know English, and asks
  whether everything in it is true.
- Suggestions for a CV leave the wording alone. They're about what to put first, which the rules can
  tell in any language. A skill joins the list only if its name is the same everywhere: "CI/CD" does,
  "Data pipelines" doesn't.

## Options we turned down

- Translating someone's CV. A model would write every line of it, and none of our checks could read
  them.
- Cutting long words in two. The lines would be more even, but a system that looks for a word in the
  PDF finds two halves.
- Asking people what language their CV is in. A few words tell, and whoever wants something else can
  choose it.
- Letters in Finnish or Swedish by a model. Decision 6 has the reason: nobody would check them.

## What it means

- `cv/wording.py` has the words of each language and tells the language of a text. For another language
  it needs one more entry there, the names of languages in `reading/language_names.py` (from Unicode's
  CLDR), and a choice on the design page.
- `typeset/design.py` has the styles as they are for a text in each language.
- Someone who writes half of their CV in English and half in Finnish gets the headings of the larger
  half.

# 21. Only what a job needs goes along, and scans are read on our own server

Date: 2026-12-26. Status: accepted.

## Context

An application is more than a letter and a CV now and then. A startup wants a sample of someone's work, a
university the transcript, a company in Munich three work certificates and the degree. In Finland people
bring theirs to the interview. So whoever looks for a job has a folder with names such as `scan_0021.pdf`
in it, and goes through it for every application.

Those papers also know things that the profile doesn't: the month someone left, the exact name of a
degree, what a former manager wrote about them. And many Finnish ones have a personal identity code on
them, which no employer needs before there's a contract.

## Decision

People keep up to 40 documents here, as PDFs or as photos of the pages. The app treats them in four steps.

**What it is.** There are eight kinds: work certificate, degree certificate, transcript, certificate of a
course, language certificate, reference letter, work sample, and something else. Rules know the words that
each of them has in English, Finnish, Swedish and German, and find what it's about, who it's from and when
it was written. A small model is asked only when the rules can't tell. What it answers has to stand in the
text. The person sees what came out, and what they say counts.

**What nobody needs to see.** Rules look for identity codes and birth dates, and say when there's one. A
press puts a black bar over it, and people can draw bars of their own over a grade or a salary. A page with
a bar on it goes out as a picture. The text under the bar would still be there otherwise, for anyone who
copies it. The file they added stays as it is.

**What it could add to the profile.** Each fact is an offer: a job that's missing, a date, a skill, a
language level, a sentence that a manager wrote. They're worked out anew from the document and the profile
as both are now. Nothing changes without a yes, and each yes can be taken back.

**What goes along.** Rules read what the ad asks for and suggest the letter, the CV and only those documents
that it asks for, that are usual in that country, or that prove something the job can't do without. The rest
is there under a fold. What the ad wants and nobody has here is named, with where to get it. All of it comes
as one PDF, as a ZIP file or file by file, in the order that's usual. Every name is ready to send:
`Mira-Lind-Work-Certificate-Saunavuoro.pdf`.

Before an interview in person, the same documents are listed under "What to take along", with one PDF to
print.

### Who reads a scan

Most work certificates are on paper, so many files are scans or photos. A model that looks at pictures could
read them. It would also get the identity code, the birth date and the manager's signature, and nobody can
take those out before it has looked.

So Tesseract reads them, on the server that has the file anyway. It knows Finnish, Swedish, English and
German at once, turns a page that lies on its side, and says where each word stands, which is what the bars
need. No model sees anything of a scan, because we can miss a code in a picture.

Three kinds of files never go to a model: scans and photos, files with an identity code in them, and what
looks like a letter of reference.

## What we looked at

- What guides say. In Finland certificates are for the interview
  ([Job Market Finland](https://tyomarkkinatori.fi/en/henkiloasiakkaat/tyonhaku/vinkkeja-tyonhakuun),
  [Duunitori](https://duunitori.fi/tyoelama/mita-mukaan-tyohaastatteluun/)). In Germany they're part of the
  application: work certificates first, then the highest degree, and ten pages in all are enough
  ([Karrierebibel](https://karrierebibel.de/bewerbung-anlagenverzeichnis/)).
- 1,403 real ads from company job boards. Of those, 138 ask for a CV by name, 27 for a letter and 17 for
  samples of someone's work. The words for the rest mostly mean something else there, such as a product
  portfolio or clear recommendations, so a word only counts in a sentence about applying.
- 25 made-up papers in four languages, each as a PDF, as a scan and as a photo from a phone. The rules know
  the kind of all 25. Of 125 details they find 119 in the scans, against all of them in the PDFs.
- What fits on the server. Tesseract with four languages takes 52 MB there. The packages of RapidOCR, which
  runs newer models, are 130 MB before they're unpacked.
- Vercel ends a request with more than 4.5 MB in it, and so does an answer,
  [unless it's streamed](https://vercel.com/docs/functions/limitations). Bigger files go straight to the
  storage and are fetched from there, and packs are streamed.

## Options we turned down

- Sending everything along. Too many attachments hurt an application, and a certificate that has nothing to
  do with the job says that nobody has read the ad.
- A model for every document. Rules do as well with papers that have looked the same for thirty years, they
  need no provider, and they answer at once.
- A bar over the text and nothing else. It looks covered, and it isn't.
- Reading scanned CVs the same way. A CV goes to a model once the contact details are out, and a phone number
  with one wrong digit would slip past that. A scanned CV is still turned away, with the reason.
- Small pictures of the pages in the list. Each would have to be made on the server, which has four hours of
  computing a month. An icon for each kind does.
- A line such as "Attachments: work certificate" at the end of a letter. The guides for Finland that we read
  don't ask for it, and it's wrong as soon as someone changes what goes along.

## What it means

- Everyone has 40 MB, because the free storage holds 1 GB for all of them. Heavy scans are made lighter when
  they come in.
- Grain and folds still beat Tesseract. Then the file's name is all there is to go by, and the person says
  what it is. After 20 seconds it stops trying.
- A page that somebody covered can't be searched any more.
- The demo has four made-up documents, and each says at its foot that it's made up. Visitors can cover the
  identity code, take a skill from a certificate and pack a ZIP file, but not add files of their own. They'd
  be on our server, and nobody knows whose they are.

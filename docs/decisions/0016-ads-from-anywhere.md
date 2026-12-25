# 16. People bring ads from anywhere, and rules read them

Date: 2026-12-25. Status: accepted.

## Context

The boards that Landswell reads belong to some 50 employers (decision 2). People find ads in many other
places: on Duunitori or LinkedIn, on a small company's own site, in a PDF from a friend. Until now they
could paste the text of such an ad, but had to type the title and the employer themselves, and a link
only worked for five systems.

## Decision

One page takes whatever someone has: a link, a text, a file, a picture. It shows what it found, they
correct it, and then the job is in. Nothing is stored before that, and only the person who added a job
sees it.

A link is opened from our server, under rules that don't bend:

- Only public addresses. We look up the name ourselves and connect to the address we've checked, also
  after a redirect, so no link leads into the server's own network.
- At most 5 MB, five redirects and 20 seconds.
- We follow the site's robots.txt and say who we are. When a site turns us away, that's its answer.
- LinkedIn and JobTeaser aren't opened at all, because their terms forbid it.

What someone's own browser shows them is another matter. A button for the bookmarks bar brings over the
page they have open, and on Android the Share menu does. The page travels behind the "#" of an address,
which browsers don't send to a server. Any site could open such an address too, so a page or a text that
comes this way is only read, and a link has to be confirmed first.

Rules read the ad, not a model. What a page tells search engines about its job counts first, then its
headings and labels, then the sentences of the ad. Whatever isn't certain stays empty and is asked for.
From a picture a model copies the words, line by line, and the same rules read those. It gets the
picture in strips, because it sees no more than about 645,000 dots of one at a time.

## What we measured

- 1,300 real ads, copied in the three ways that browsers and sites do it: the employer was right in 98
  of 100, and the title too when it stood above the ad. Where the rules weren't sure, they left it empty.
- 29 saved pages of employers and job sites: the title, the employer and the whole text were right on
  every one with an open job.
- The same ads with all their lines stuck together, the way one job site hands them out: 88 of 100
  line ends came back. Of the skills that the ads ask for, the rules then found 85 of 100, and only 4
  before. A normal text stays as it is.
- 24 sites opened from a server on Christmas Day: Futurice, Reaktor and Wolt came out well from their
  own pages. Duunitori, Jobly, Workday and SmartRecruiters turned us away, and Valtiolle.fi, Kuntarekry
  and Work in Finland only show their ads in a browser. For those there's the button.

## Options we turned down

- Passing for a browser, or paying a service that does. That goes around what a site has decided.
- A browser of our own on a server. It would open the pages that only work in one, for ten minutes a day
  on a free plan. The person's own browser does it better.
- A browser extension. It needs a store and the right to read every page. A bookmark needs neither.
- A model that reads the ad. All of our users share a few hundred questions a day, and a model fills
  gaps with what sounds right. The rules leave them empty.
- Showing everybody the ads that people add. They're someone else's texts, and nobody has checked them.

## Consequences

- Sites change, and rules that fit today may miss something next year. Whoever adds a job sees what was
  found before it's stored, and can correct it later.
- A job can be here twice, from a board and added by hand. The page says so when title and employer are
  the same.
- Every pattern that reads somebody else's text has a limit on how long it may take, and a test holds it
  to that (`tests/test_slow_texts.py`).

# 20. People can pick a model, and pay for a strong one themselves

Date: 2026-12-26. Status: accepted.

## Context

Everyone here shares a few free models (decision 3). Rules hold what they write to the facts, so it's
true, but there are models that are a good deal stronger, and each question to one of those costs
money. The app has none (decision 1). A key of mine for everybody would be empty as soon as somebody
likes the agent.

People may also have a favourite already, or a company that they don't want to send their work life to.

## Decision

In the settings people pick a model for four kinds of work: letters and answers, suggestions for their
CV, interview practice, and the agent. A small button beside each of those leads to the same list. Until
they pick, it says "Automatic", and the app takes the shared one that suits the work best, or another
when that one is busy. The shared ones can be picked by name as well.

For all other models people connect an account of their own at [OpenRouter](https://openrouter.ai),
which has the models of some sixty companies. They press a button, say yes on OpenRouter's page and are
back where they were, with the model picked. What they use there is between them and OpenRouter, and the
app adds nothing to the price.

The list has models that can keep to a form and use tools, because the app needs both, and that at least
one company runs without keeping anything. On 26 December 2026 those were 184. Each says who makes it,
what a letter or a goal costs with it, and how strong it is in the tests of
[Artificial Analysis](https://artificialanalysis.ai/methodology/intelligence-benchmarking). Those tests
are about knowledge, science and code, so the list adds that they don't say how well a model writes. The
strongest comes first, then the best for a tenth of its price, and then the best free one.

What it costs was measured with real ads. A letter reads about 6,000 tokens and writes 3,000, with the
thinking and the corrections. With Claude Sonnet 5.6 that's 4 cents, and a longer goal for the agent is
8. One good model is free there for 50 questions a day.

Each question says which companies may answer it: only those that keep nothing and learn nothing from it.
OpenRouter has a switch for that, and it lets companies through that hold on to a question for a while to
look for misuse, unless someone has ruled that out in their account. So the app reads which ones do and
asks the others by name. The scheduler looks once a day whether that's still true. When nobody runs a
model that way any more, it isn't asked, and whoever picked it hears why.

The connection is OAuth with PKCE, so the code that comes back through the browser is worth nothing
without what the page kept to itself. The key that we get for it is locked before it goes into the
database, with a secret that only the server has, and it opens for one person only. The app never shows
it, and it isn't in the file with someone's data. At OpenRouter people can give it a limit or delete it.

When someone's own model has no answer, a shared one takes over, so nobody goes without a letter because
their credit ran out. They hear what was wrong, as only they can put it right.

The rules stay the same for every model: what none of them gets to see, the check of each sentence, and
the agent's question before it changes something. When sentences have to be written again, the model that
someone picked gets both tries, so that a letter sounds like one person. Only the agent may do more for
someone who pays for it, 16 questions and 150,000 tokens in place of 9 and 45,000. That limit was there
for the free plans.

## Options we turned down

- A field to paste a key into. People would have to make one and carry it over, and a key that has been
  in a clipboard is one more thing to lose.
- One paid account for everyone. It costs money, and then it needs limits that take away what a strong
  model is good for.
- An account at each company. That's another button and another bill for each, and most of them have no
  way to connect an app with a button.
- All models that OpenRouter has. Most of those we leave out can't do the work, or somebody keeps what
  they read.
- Prices per million tokens. Nobody knows how many tokens a letter has.
- Strong models for everything else, such as reading CVs and ads. The free ones are good at it
  ([the numbers](../evals.md)), and it happens in the background, where people wouldn't see what they pay
  for.

## What it means

- The app still costs nobody anything, unless they decide otherwise.
- We go by what OpenRouter says about each company. Nobody can check that from the outside, and the page
  says who it comes from.
- Whether the strong ones write better letters hasn't been measured. [Issue 24](https://github.com/theanasuddin/landswell/issues/24)
  is about comparing letters without knowing who wrote them.
- A server with no key to Groq, Cloudflare or of its own (`SEALING_SECRET`) can't lock anything, so it only
  offers the shared models.
- The demo asks no models. Its settings say that there's a choice.

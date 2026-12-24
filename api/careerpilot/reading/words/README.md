# The words the spelling check knows

`spelling.py` finds typos such as "recieved" in someone's CV and letters. It runs on our own server and asks no model. A word counts as a typo when none of these lists has it and a word that everybody uses is one slip away.

| List | What's in it | Where it's from |
|---|---|---|
| `often.txt` | 11,112 words that everybody uses | SCOWL, sizes up to 20 |
| `usual.txt` | 29,430 more that most people know | SCOWL, sizes 21 to 35 |
| `rare.txt` | 20,918 rarer words, names included, that would look like a typo of another word. The rest of SCOWL's rare words aren't close to anything, so they needn't be here | SCOWL, sizes up to 80 |
| `field.txt` | words of software, data, business and studies that the first two lack | by hand |
| `titles.txt` | words in the names of jobs, degrees, schools and skills | by hand |
| `titles-abroad.txt` | what stands there in other languages, one letter away: "Profesor", "Universita" | by hand |
| `typos.txt` | typos that the check can't see, because they're a word too ("formated", "persue") or have more than one slip, and what they stand for | by hand |

## When it doubts a word that's right

Add the word to `field.txt` and make the lists from SCOWL again, because which rare words matter depends on all the others:

```
cd api
uv run --with zstandard python -m careerpilot.scripts.word_lists /tmp/words
```

It downloads 2 MB, checks the SHA-256 and takes a minute. Do the same after a change to `spelling.py`.

## How well it works

Measured on 24 December 2026:

- It finds 84% of 39,000 known misspellings of the words in `often.txt`, and names the right word for 82%.
- In 1,348 English job ads with 1.2 million words, it finds 20 real mistakes. What it doubts for no reason are five words, all from lines in German or French.
- Of 8,690 names of brands, tools, programming languages and companies it doubts seven when they stand among someone's skills, five inside a sentence and 28 as its first word. Those play on a word, such as "Moove" and "Showwcase".

It misses typos in words with fewer than five letters, and most of those with two slips. To doubt a word that's right is worse.

## Licence

SCOWL (Spell Checker Oriented Word Lists) is by Kevin Atkinson and others, who let everyone use, change and share it as long as their notice stays with it: `scowl-copyright.txt`. The lists come from Ubuntu's package `scowl` 2020.12.07.

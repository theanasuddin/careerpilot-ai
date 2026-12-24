"""Make the word lists in careerpilot/reading/words that come from SCOWL, Kevin Atkinson's word
lists for spell checkers, by way of Ubuntu's package:

    uv run --with zstandard python -m careerpilot.scripts.word_lists /tmp/words

The other lists in that folder are written by hand. Run this again after a change to one of them
or to `spelling.py`, because `rare.txt` depends on them.
"""

import re
import sys
import unicodedata
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from careerpilot.reading import spelling
from careerpilot.scripts.packages import UBUNTU, fetch, files_in

SCOWL = f"{UBUNTU}/s/scowl/scowl_2020.12.07-2_all.deb"
SHA_256 = "e7982d627a52b45c254e41ebbb7c937321d232988f2c8264917cc7ae793aeba0"
LISTS, NOTICE = "./usr/share/dict/scowl/", "./usr/share/doc/scowl/copyright"

# SCOWL puts each word in a size: the smaller, the more people know it. Its largest one, 95, has
# many misspellings, so it stays out.
OFTEN, USUAL, RARE = 20, 35, 80
ENGLISH = {"english", "american", "british", "british_z", "canadian", "australian"}
# Names, contractions and other ways to spell a word can only be right, never what was meant.
MEANT = {"words"}


def main() -> None:
    work = Path(sys.argv[1])
    work.mkdir(parents=True, exist_ok=True)
    everyday: dict[str, int] = {}
    every: set[str] = set()
    notice = b""
    with files_in(fetch(SCOWL, SHA_256, work)) as files:
        for file in files:
            stored = files.extractfile(file) if file.isfile() else None
            if stored is None:
                continue
            if file.name == NOTICE:
                notice = stored.read()
            if not file.name.startswith(LISTS):
                continue
            # "british_variant_1-words.35"
            name, _, size = file.name.removeprefix(LISTS).rpartition(".")
            language, _, kind = name.partition("-")
            words = {_plain(word) for word in stored.read().decode().split()}
            if int(size) <= RARE:
                every |= words
            if language in ENGLISH and kind in MEANT:
                for word in words:
                    everyday[word] = min(int(size), everyday.get(word, RARE))
    often = {word for word, size in everyday.items() if size <= OFTEN}
    usual = {word for word, size in everyday.items() if OFTEN < size <= USUAL}
    _write("often", often)
    _write("usual", usual)
    # Of all the others, only those matter that the check would take for a typo.
    _write("rare", set())
    others = sorted(every - often - usual)
    with ProcessPoolExecutor() as pool:
        doubted = pool.map(_is_doubted, others, chunksize=1000)
        _write("rare", {word for word, doubt in zip(others, doubted, strict=True) if doubt})
    (spelling.WORDS / "scowl-copyright.txt").write_bytes(notice)


def _is_doubted(word: str) -> bool:
    if word in spelling.typos():
        return False
    looks = spelling.what_was_meant, spelling.title_meant, spelling.name_meant
    return any(look(word) for look in looks)


def _plain(word: str) -> str:
    """ "Café's" as "cafe"."""
    letters = unicodedata.normalize("NFKD", word)
    return "".join(filter(str.isascii, letters)).lower().removesuffix("'s")


def _write(name: str, words: set[str]) -> None:
    kept = sorted(word for word in words if re.fullmatch(r"[a-z]{2,}", word))
    (spelling.WORDS / f"{name}.txt").write_text("".join(f"{word}\n" for word in kept))
    print(f"{len(kept):,} words in {name}.txt")


if __name__ == "__main__":
    main()

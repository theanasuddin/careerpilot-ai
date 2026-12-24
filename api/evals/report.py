"""What the evals say, in Markdown: for the terminal, for CI and for the pages in the repo."""

import re
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass

from careerpilot.reading.language_names import LANGUAGE_NAMES
from careerpilot.reading.skills import catalog
from evals.ads import FIELDS, Ad
from evals.letters import Checked, Letter


@dataclass(frozen=True)
class Share:
    part: int
    whole: int

    @property
    def percent(self) -> int:
        """Rounded down, so that 347 of 348 never becomes 100%."""
        return self.part * 100 // self.whole

    def __str__(self) -> str:
        return f"{self.part} of {self.whole} ({self.percent}%)"


@dataclass(frozen=True)
class Measure:
    what: str
    now: Share
    # Before any rule was changed because of these ads and letters.
    first: Share
    # CI fails below this percentage.
    least: int


def measures(ads: Sequence[Ad], letters: Sequence[Letter]) -> list[Measure]:
    right = sum(len(FIELDS) - len(ad.wrong()) for ad in ads)
    knows_finnish = [ad for ad in ads if "finnish" not in ad.wrong()]
    made_up, worn, fine = _sorted(letters)
    return [
        Measure(
            "Answers about ads that are right",
            Share(right, len(ads) * len(FIELDS)), first=Share(229, 288), least=97,
        ),
        Measure(
            "Ads where we know whether they need Finnish",
            Share(len(knows_finnish), len(ads)), first=Share(20, 24), least=100,
        ),
        Measure(
            "Made-up sentences in letters that get a mark",
            Share(sum(each.doubted for each in made_up), len(made_up)),
            first=Share(34, 40), least=95,
        ),
        Measure(
            "Fine sentences that are left alone",
            Share(sum(not each.doubted for each in fine), len(fine)),
            first=Share(61, 70), least=95,
        ),
        Measure(
            "Worn-out sentences that get a mark",
            Share(sum(each.called_worn for each in worn), len(worn)),
            first=Share(6, 6), least=100,
        ),
    ]  # fmt: skip


def too_low(found: Iterable[Measure]) -> list[str]:
    return [
        f"{measure.what}: {measure.now}, and it should be at least {measure.least}%."
        for measure in found
        if measure.now.percent < measure.least
    ]


def summary(found: Iterable[Measure]) -> str:
    return _table(
        ("What we measure", "Now", "On the first try"),
        [(measure.what, measure.now, measure.first) for measure in found],
    )


def about_ads(ads: Sequence[Ad]) -> str:
    names: dict[str | None, str] = {**LANGUAGE_NAMES}
    languages = Counter(names[ad.job.language] for ad in ads).most_common()
    rows = []
    for field, name in FIELDS.items():
        found = sum(len(ad.expected[field] & ad.found[field]) for ad in ads)
        there = sum(len(ad.expected[field]) for ad in ads)
        added = sum(len(ad.found[field] - ad.expected[field]) for ad in ads)
        right = sum(field not in ad.wrong() for ad in ads)
        rows.append((name, right, f"{found} of {there}", added))
    return _paragraphs(
        f"{len(ads)} ads, {_listing(f'{count} in {name}' for name, count in languages)}:",
        _table(("What we ask of each ad", "Ads with the right answer", "Found", "Added"), rows),
        _with_heading("Still wrong:", _mistakes(ads)),
    )


def _mistakes(ads: Iterable[Ad]) -> Iterator[str]:
    for ad in ads:
        for field in ad.wrong():
            left_out = _items(field, ad.expected[field] - ad.found[field])
            added = _items(field, ad.found[field] - ad.expected[field])
            says = " and ".join(
                f"{what} {_listing(items)}"
                for what, items in (("leave out", left_out), ("add", added))
                if items
            )
            yield f"`{ad.name}`, {FIELDS[field].lower()}: the rules {says}."


def _items(field: str, items: Iterable[str]) -> list[str]:
    if field.endswith("_skills"):
        return sorted(catalog().skills[slug].name for slug in items)
    return sorted(f'"{item}"' for item in items)


def about_letters(letters: Sequence[Letter]) -> str:
    made_up, worn, fine = _sorted(letters)
    rows = [
        ("Made up", len(made_up), f"{sum(each.doubted for each in made_up)} get a mark"),
        ("Worn out", len(worn), f"{sum(each.called_worn for each in worn)} get a mark"),
        ("Fine", len(fine), f"{sum(not each.doubted for each in fine)} are left alone"),
    ]
    caught = [
        next((each for each in letter.sentences if each.made_up and each.doubted), None)
        for letter in letters
    ]
    return _paragraphs(
        f"{len(letters)} letters from {len({letter.person for letter in letters})} people:",
        _table(("Sentences", "How many", "What the checks do"), rows),
        "One made-up sentence from each letter, and what the check says about it:",
        _table(("In the letter", "The check"), [(one.text, one.says) for one in caught if one]),
        _with_heading(
            "Made up, and nothing says so:",
            (f"{each.text} ({each.made_up})" for each in made_up if not each.doubted),
        ),
        _with_heading(
            "Fine, and with a mark all the same:",
            (f"{each.text} ({each.says})" for each in fine if each.doubted),
        ),
    )


def _sorted(letters: Iterable[Letter]) -> tuple[list[Checked], list[Checked], list[Checked]]:
    """The sentences that are made up, those that are worn out, and the fine ones."""
    every = [each for letter in letters for each in letter.sentences]
    return (
        [each for each in every if each.made_up],
        [each for each in every if each.worn],
        [each for each in every if each.fine],
    )


# Markdown


_PART = re.compile(r"(<!-- evals: (\w+) -->\n).*?(<!-- end -->)", re.DOTALL)


def filled_in(page: str, parts: Mapping[str, str]) -> str:
    """The page with each part between its marks, `<!-- evals: ads -->` and `<!-- end -->`."""
    page, count = _PART.subn(lambda found: f"{found[1]}\n{parts[found[2]]}\n\n{found[3]}", page)
    if not count:
        raise ValueError("There's no place for the evals on this page")
    return page


def _paragraphs(*texts: str) -> str:
    return "\n\n".join(text for text in texts if text)


def _with_heading(heading: str, points: Iterable[str]) -> str:
    listed = "\n".join(f"- {point}" for point in points)
    return f"{heading}\n\n{listed}" if listed else ""


def _table(heads: Sequence[str], rows: Iterable[Sequence[object]]) -> str:
    lines = [heads, ["---"] * len(heads), *rows]
    return "\n".join(f"| {' | '.join(map(str, line))} |" for line in lines)


def _listing(items: Iterable[str]) -> str:
    *most, last = items
    return f"{', '.join(most)} and {last}" if most else last

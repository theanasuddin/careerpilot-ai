"""uv run python -m evals [--write | --check]"""

import argparse
import sys
from pathlib import Path

from evals.ads import read_ads
from evals.letters import read_letters
from evals.report import about_ads, about_letters, filled_in, measures, summary, too_low

ROOT = Path(__file__).parents[2]
PAGES = (ROOT / "README.md", ROOT / "docs" / "evals.md")


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="evals", description="How often our rules agree with answers written by hand."
    )
    does = parser.add_mutually_exclusive_group()
    does.add_argument(
        "--write", action="store_true", help="put the numbers into README.md and docs/evals.md"
    )
    does.add_argument(
        "--check",
        action="store_true",
        help="fail when a number is too low or a page is out of date",
    )
    asked = parser.parse_args()

    ads, letters = read_ads(), read_letters()
    found = measures(ads, letters)
    parts = {"summary": summary(found), "ads": about_ads(ads), "letters": about_letters(letters)}
    print("\n\n".join(parts.values()))

    wrong = too_low(found)
    for path in PAGES if asked.write or asked.check else ():
        page = path.read_text(encoding="utf-8")
        filled = filled_in(page, parts)
        if asked.write:
            path.write_text(filled, encoding="utf-8")
        elif filled != page:
            wrong.append(f"{path.name} has other numbers. Run `uv run python -m evals --write`.")
    if asked.check and wrong:
        print("", *wrong, sep="\n", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

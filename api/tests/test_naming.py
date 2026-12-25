import pytest

from landswell.cv.wording import WORDINGS, PaperLanguage
from landswell.documents.naming import name_of_file


@pytest.mark.parametrize(
    ("parts", "name"),
    [
        (("Mira Lind", "CV", "Kaarnavene Labs"), "Mira-Lind-CV-Kaarnavene-Labs"),
        (("mira  lind", "cover letter"), "Mira-Lind-Cover-Letter"),
        (("Juha-Pekka Mäkinen", "CV", "Ålandsbanken"), "Juha-Pekka-Makinen-CV-Alandsbanken"),
        (("Søren Łęcki", "CV"), "Soren-Lecki-CV"),
        (("Анна Петрова", "CV"), "Анна-Петрова-CV"),
        # The marks on these are part of the word.
        (("আনাস", "CV"), "আনাস-CV"),
        (("", "CV", "  "), "CV"),
        (("Backend Developer (Python)",), "Backend-Developer-Python"),
        (("Software Engineer II - Payments | Remote",), "Software-Engineer-II-Payments-Remote"),
        (("Senior C++ / C# Engineer (m/w/d)",), "Senior-Cpp-C-Sharp-Engineer"),
        (("Head of R&D (all genders)",), "Head-of-RD"),
        (("Domino\u2019s", "iLOQ"), "Dominos-iLOQ"),
        # It ends with a whole word, however long the title is.
        (
            ("Senior Java Engineer, Distributed Systems, Serverless, Search",),
            "Senior-Java-Engineer-Distributed-Systems",
        ),
        (("x" * 80, "CV"), "X" + "x" * 47 + "-CV"),
    ],
)
def test_a_name_has_letters_numbers_and_hyphens(parts: tuple[str, ...], name: str) -> None:
    assert name_of_file(*parts) == name


@pytest.mark.parametrize(
    ("written", "names"),
    [
        ("en", ("Jorg-Mull-CV", "Jorg-Mull-Cover-Letter", "Jorg-Mull-Application")),
        ("fi", ("Jorg-Mull-CV", "Jorg-Mull-Hakemuskirje", "Jorg-Mull-Hakemus")),
        ("sv", ("Jorg-Mull-CV", "Jorg-Mull-Personligt-Brev", "Jorg-Mull-Ansokan")),
        ("de", ("Joerg-Muell-Lebenslauf", "Joerg-Muell-Anschreiben", "Joerg-Muell-Bewerbung")),
    ],
)
def test_a_name_is_in_the_language_of_the_file(
    written: PaperLanguage, names: tuple[str, str, str]
) -> None:
    words = WORDINGS[written]
    kinds = (words.cv, words.letter, words.both)
    assert tuple(name_of_file("Jörg Müll", kind, written=written) for kind in kinds) == names

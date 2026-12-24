"""Typos: what the check finds, and all the words it has to leave alone."""

import re

import pytest

from careerpilot.reading import spelling
from careerpilot.reading.spelling import Kind, is_english, name_meant, typos_in, words

FILES = ("often", "usual", "field", "rare")


def seen(text: str, *known: str, kind: Kind = "text") -> dict[str, tuple[str, ...]]:
    found = typos_in(text, known, kind)
    assert all(text[typo.start :].startswith(typo.word) for typo in found)
    return {typo.word: typo.meant for typo in found}


@pytest.mark.parametrize(
    ("text", "word", "meant"),
    [
        ("Built the API that recieved every order.", "recieved", "received"),
        ("Led the developement of the search.", "developement", "development"),
        ("Wrote the managment reports.", "managment", "management"),
        ("Kept the data seperate for each shop.", "seperate", "separate"),
        ("Worked in a succesful team.", "succesful", "successful"),
        # One in a dictionary, and still nobody means it.
        ("Wrote formated reports for sales.", "formated", "formatted"),
        ("Fixed alot of bugs.", "alot", "a lot"),
        ("I dont like slow pages.", "dont", "don't"),
        # Two slips in one word.
        ("Ran the comunnication with the shops.", "comunnication", "communication"),
        ("Compared the technologys of three vendors.", "technologys", "technologies"),
        # At the start of a sentence, a word keeps its capital.
        ("Recieved a prize. Developped the app.", "Recieved", "Received"),
        ("Recieved a prize. Developped the app.", "Developped", "Developed"),
        # Names of tools, wherever they stand.
        ("Moved four services to Kuberntes.", "Kuberntes", "Kubernetes"),
        ("Queries in Postgersql.", "Postgersql", "PostgreSQL"),
        ("Kept the the search fast.", "the the", "the"),
        ("The the search got fast.", "The the", "The"),
    ],
)
def test_finds_a_typo(text: str, word: str, meant: str) -> None:
    assert seen(text)[word][0] == meant


@pytest.mark.parametrize(
    "text",
    [
        "Trustly's checkout and Metropolia's library both ran on it.",
        "Linkerd, Thanos and Gradle were new to the team at Kojamo.",
        "Digia was the customer. Neste came later, and Posti after that.",
        "Colour and color, organise and organize, centre and center are all fine.",
        "Refactored the microservices, dockerised them and wrote webhooks.",
        "See https://example.com/recieved, mail recieved@example.com or run `recieved --all`.",
        "Called getOrders and recieved_at from utils.recieved in v2 of R2D2.",
        "What it is is up to them, and what they had had was in in-person meetings.",
        "Tested the button Sign In in the app.",
        "It's the users' data, isn't it, and Mira's too.",
        "The cooperation of Tieto and Reaktor, on Projekt Kesä.",
    ],
)
def test_leaves_a_right_word_alone(text: str) -> None:
    assert seen(text) == {}


def test_names_that_belong_to_them() -> None:
    text = "Ran the servicce for the shops of Helth."
    assert set(seen(text)) == {"servicce"}
    assert set(seen("Helth sells shoes, and I built its helth page.")) == {"Helth", "helth"}
    assert seen("Helth sells shoes, and I built its helth page.", "helth") == {}


def test_another_language() -> None:
    assert is_english("Built the search in Python.")
    # Neither the halves of a word nor a single letter tell, and Spanish has an "a" as well.
    assert is_english("I'd like to recieve a prize.")
    assert not is_english("Voy a la sede a pie.")
    # Nothing in small letters tells.
    assert is_english("Python, SQL") and is_english("https://github.com/mira")
    assert not is_english("Rakensin haun Pythonilla ja kirjoitin testit.")
    assert seen("Ich habe die Suche in Python gebaut und Tests geschriben.") == {}


@pytest.mark.parametrize(
    ("text", "right"),
    [
        ("Senior Sofware Engineer", "Software"),
        ("Techincal Lead", "Technical"),
        ("Backend develper, Java and SQL", "developer"),
        ("Bachelor of Buisness Administration", "Business"),
    ],
)
def test_titles(text: str, right: str) -> None:
    [meant] = seen(text, kind="title").values()
    assert meant == (right,)
    # In a sentence, a word with a capital is a name.
    assert text == "Backend develper, Java and SQL" or "Senior" not in seen(f"Worked as {text}.")


def test_titles_with_one_word_that_tells() -> None:
    """It's the typo itself, so nothing says that they're English."""
    for text, right in {"Data enginer": "engineer", "Software develper": "developer"}.items():
        assert list(seen(text, kind="title").values()) == [(right,)]
    for title in ("Data insin\u00f6ri", "Chef de projet", "Projektleiterin", "Diplom kandidat"):
        assert seen(title, kind="title") == {}


@pytest.mark.parametrize(
    ("skill", "right"),
    [
        ("Problem solvng", "solving"),
        ("Problem Solvng", "Solving"),
        ("CI/CD piplines", "pipelines"),
        ("Comunication", "Communication"),
        ("Kuberntes (AKS)", "Kubernetes"),
    ],
)
def test_skills(skill: str, right: str) -> None:
    assert list(seen(skill, kind="skill").values()) == [(right,)]


def test_a_skill_of_one_word_is_probably_a_name() -> None:
    for skill in (
        "Carrd",
        "Upptime",
        "Automatad",
        "pygments",
        "Moonrepo",
        "Suomi",
        "Kundtj\u00e4nst",
    ):
        assert seen(skill, kind="skill") == {}


def test_names_of_skills() -> None:
    assert name_meant("github acitons") == ("GitHub Actions",)
    assert name_meant("java script") == ("JavaScript",)
    assert name_meant("rest api's") == ("REST APIs",)
    # Another service, a version, and one of them.
    for name in ("amazon ses", "junit5", "protocol buffer", "azure devop"):
        assert name_meant(name) == (), name


def test_schools_and_projects_have_names_of_their_own() -> None:
    assert seen("Univeristy of Helsinki", kind="name") == {"Univeristy": ("University",)}
    assert seen("Metropolia University of Aplied Sciences", kind="name") == {"Aplied": ("Applied",)}
    for name in (
        "Universita di Bologna", "Kafkas University", "Haaga-Helia", "Technische Universiteit",
        "Arcada", "Lerna", "Kitchn", "Pythonista",
    ):  # fmt: skip
        assert seen(name, kind="name") == {}


def test_titles_in_other_languages() -> None:
    for title in ("Data Analist", "Profesor Asociado", "Assistent Manager", "Technicien Support"):
        assert seen(title, kind="title") == {}


def test_two_words_that_are_as_likely() -> None:
    assert seen("Wrote the bluss of it.")["bluss"] == ("bless", "bliss")


def test_the_lists_fit_together() -> None:
    lists = {name: words(name) for name in FILES}
    for name, those in lists.items():
        assert those, name
        assert all(re.fullmatch(r"[a-z]{2,}", word) for word in those), name
        for other in FILES[FILES.index(name) + 1 :]:
            assert not those & lists[other], f"{name} and {other}"
    everyday = lists["often"] | lists["usual"] | lists["field"]
    assert words("titles") <= everyday
    assert not any(spelling.is_word(word) for word in words("titles-abroad"))


def test_every_typo_has_a_word_that_it_stands_for() -> None:
    for wrong, meant in spelling.typos().items():
        assert wrong not in meant
        for right in meant:
            plain = right.replace("n't", "").replace("'", " ").split()
            assert all(len(word) < 3 or spelling.is_word(word) for word in plain), wrong


def test_the_rare_words_were_made_for_this_check() -> None:
    """They're the ones that it would doubt. When most aren't, the lists need to be made again."""
    sample = sorted(words("rare"))[::100]
    everything = spelling.words
    try:
        spelling.words = lambda name: frozenset() if name == "rare" else everything(name)  # type: ignore[assignment]
        spelling.what_was_meant.cache_clear()
        looks = spelling.what_was_meant, spelling.title_meant, spelling.name_meant
        doubted = [word for word in sample if any(look(word) for look in looks)]
    finally:
        spelling.words = everything
        spelling.what_was_meant.cache_clear()
    assert doubted == sample

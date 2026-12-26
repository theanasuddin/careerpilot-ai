"""How someone writes: what's measured, which passages show it, and what a model and the checks
make of it."""

import pytest

from landswell.letters.instructions import for_a_fix, for_a_letter
from landswell.letters.review import review
from landswell.letters.style import habits_in
from landswell.letters.text import contracted, sentences_of, words_in, written_out
from landswell.voice.measure import (
    LENGTHS,
    Corrections,
    Manner,
    corrected,
    favourites_in,
    measure,
    paragraphs_of,
)
from landswell.voice.passages import FEWEST_WORDS, MOST_WORDS, passages_in
from landswell.voice.spelling import spelled, spelling_of
from landswell.voice.suggest import suggested
from landswell.voice.voice import LONG, LONGEST, Voice, closest, familiar_words
from tests.letter_helpers import grounds
from tests.voice_helpers import CHATTY, FORMAL, TERSE


def manner_of(text: str) -> Manner:
    found = measure([text])
    assert found is not None
    return found


def own(text: str, **more: object) -> Voice:
    texts = [text]
    return Voice(
        "own", manner_of(text), tuple(passages_in(texts)[:2]), familiar=familiar_words(texts),
        **more,  # type: ignore[arg-type]
    )  # fmt: skip


# What's measured


def test_what_a_chatty_text_shows() -> None:
    found = manner_of(CHATTY)
    assert (found.length, found.is_mixed) == ("short", True)
    assert (found.contracts, found.links, found.spelling) == ("always", True, "british")
    assert (found.greeting, found.goodbye) == ("Hi", "Best wishes")
    # One question and one exclamation mark aren't a habit.
    assert (found.asks, found.exclaims) == (False, False)


def test_what_a_formal_text_shows() -> None:
    found = manner_of(FORMAL)
    assert (found.length, found.contracts, found.links) == ("medium", "never", False)
    assert found.favourites == ("therefore",)
    assert (found.greeting, found.goodbye) == ("Dear", "Yours sincerely")


def test_a_few_sentences_say_nothing_about_someone() -> None:
    assert measure([]) is None
    assert measure(["I built a map. It works."]) is None
    # Two short texts do together.
    halves = CHATTY.split("\n\n", 3)
    assert measure(halves[:3]) is None and measure(halves) is not None


def test_what_comes_up_often_is_a_habit() -> None:
    asks = "Why did it stop? I looked at the logs for an hour, and the disk was full again. "
    found = manner_of(asks * 8)
    assert found.asks and not found.exclaims
    found = manner_of(
        "It works! I ran it \u2014 once at home \u2014 and it held (both times). " * 12
    )
    assert (found.exclaims, found.dashes, found.brackets) == (True, True, True)


def test_favourites_are_small_words_that_come_up_too_often() -> None:
    text = "Actually, I like it. It's actually quite small, and actually it's quite old. " * 2
    assert favourites_in(text, words_in(text)) == ("actually", "quite")
    # Everyone says "also" now and then.
    assert favourites_in("I also wrote tests. I also read the logs.", 400) == ()


def test_only_sentences_count() -> None:
    """A letter has an address, a heading and a list of tools, and a file breaks its lines."""
    text = """\
Kaisa Lehto
Hämeenkatu 5, Tampere

Application

Dear team,

I built a page where the members of my choir can see which songs are next, and
who brings the coffee.

Python, SQL, Docker

> Could you send us your letter by Friday?

It has run since 2021. Nobody has missed the coffee."""
    assert paragraphs_of(text) == [
        "I built a page where the members of my choir can see which songs are next, and who "
        "brings the coffee.",
        "It has run since 2021. Nobody has missed the coffee.",
    ]


def test_the_person_has_the_last_word() -> None:
    found = manner_of(CHATTY)
    says = Corrections(length="long", contracts="never", links=False, favourites=("anyway",))
    now = corrected(found, says)
    assert (now.usual, now.short, now.long) == LENGTHS["long"]
    assert (now.contracts, now.links, now.favourites) == ("never", False, ("anyway",))
    # What they agree with stays as it was measured.
    assert corrected(found, Corrections(length="short")) == found
    assert now.spelling == found.spelling


# Passages


def test_passages_have_few_facts() -> None:
    passages = passages_in([CHATTY, FORMAL])
    assert all(FEWEST_WORDS <= words_in(each) <= MOST_WORDS for each in passages)
    # Two hands are heard in two texts, so the second comes from the other one.
    assert ("map" in passages[0]) != ("map" in passages[1])
    # None of them says what another says already.
    sentences = [sentence for each in passages for sentence in sentences_of(each)]
    assert len(set(sentences)) == len(sentences)


def test_nobodys_name_or_address_is_in_a_passage() -> None:
    private = (
        "I met Kaisa Lehto and Pekka Salo at Nokia in Espoo on 12 May 2021, and we spoke about 14 "
        "sensors, 3 bridges and 900 euros. Write to kaisa@example.com, or look at www.example.com. "
        "She said that it would take until 2023, and that Pekka Salo knew more about the bridges."
    )
    plain = (
        "I like to write things down before I build them. It takes an hour, and it has saved me a "
        "week more than once, because the odd cases come up on paper. My first question is always "
        "who will look at the result, and what they'd do without it."
    )
    first, *_ = passages_in([f"{private}\n\n{plain}"])
    assert first == plain
    assert not any("@" in each or "www" in each for each in passages_in([private]))


# Spelling


def test_a_text_is_in_one_spelling() -> None:
    assert spelling_of("I organised the colours at the centre.") == "british"
    assert spelling_of("I organized the colors at the center.") == "american"
    assert spelling_of("I wrote a test.") is None
    said = "Modelling the behaviour took a week."
    assert spelled(said, "american") == "Modeling the behavior took a week."
    assert spelled("Modeling the behavior took a week.", "british") == said


@pytest.mark.parametrize(
    "said",
    [
        # Names stay, and so do words with two meanings.
        "I built it for the World Health Organization.",
        "My license ran out, and I wrote a program for it.",
        "He runs the Color Center in Oulu.",
    ],
)
def test_names_and_words_with_two_meanings_stay(said: str) -> None:
    assert spelled(said, "british") == said


def test_ive_and_i_have() -> None:
    long = "I have not used it yet, and I would like to. They cannot see that it is slow."
    short = "I haven't used it yet, and I'd like to. They can't see that it's slow."
    assert contracted(long) == short and written_out(short) == long
    assert (
        written_out("It's been slow since they'd moved.")
        == "It has been slow since they had moved."
    )


# The voice


def test_nothing_changes_for_the_plain_tone() -> None:
    plain = Voice()
    assert (plain.longest, plain.uses_dashes, plain.exclaims, plain.writes_out) == (
        LONG, False, False, False,
    )  # fmt: skip
    assert plain.hello("Tulva Payments Oy") == "Dear Tulva team,"
    assert plain.hello("The Very Long Name of a Company Oy") == "Dear hiring team,"
    assert plain.bye("Mira Lind") == "Kind regards,\nMira Lind"
    assert plain.bye(None) == "Kind regards,"


def test_letters_begin_and_end_their_way() -> None:
    chatty = own(CHATTY)
    assert chatty.hello("Tulva Payments Oy") == "Hi Tulva team,"
    assert chatty.bye("Mira") == "Best wishes,\nMira"
    # What they've picked goes before what they once wrote.
    chatty = own(CHATTY, greeting="Hello", goodbye="Best regards")
    assert chatty.hello("Tulva") == "Hello Tulva team," and chatty.bye(None) == "Best regards,"
    assert Voice("formal").bye("Mira") == "Yours sincerely,\nMira"


def test_a_model_hears_how_they_write() -> None:
    chatty = own(CHATTY, avoided=("synergy",))
    told = for_a_letter(chatty)
    assert "THEIR OWN WRITING\nTwo passages this person wrote" in told
    assert all(passage in told for passage in chatty.passages)
    assert "Sentences of about 9 words, and never all alike" in told
    assert "begins with And, But or So" in told
    assert "nothing that they never say themselves: synergy." in told
    assert "has its own way to sound" in for_a_fix(chatty)
    # Its letters show what goes where, and the closest tone comes next to theirs.
    assert closest(manner_of(FORMAL)) == "formal"
    assert 'They often say "therefore".' in for_a_letter(own(FORMAL))


def test_notes_to_colleagues_dont_make_a_letter_of_notes() -> None:
    assert manner_of(TERSE).usual < 9
    assert "Sentences of about 9 words" in own(TERSE).sound


def test_without_a_text_theres_no_own_way() -> None:
    nobody = Voice("own")
    assert not nobody.is_own and nobody.tone.name == "plain" and nobody.their_own == ""


def test_long_sentences_are_fine_when_theyre_theirs() -> None:
    a_long_one = "I moved " + "one table and " * 11 + "the map."
    long = manner_of(f"{a_long_one} It works well for all of us. " * 6)
    voice = Voice("own", long)
    assert LONG < voice.longest <= LONGEST
    sentence = "I built " + "a report and " * 10 + "a map."
    assert habits_in(sentence) and not habits_in(sentence, voice=voice)


# What the checks make of it


def test_nobody_is_told_off_for_their_own_way() -> None:
    dashes = manner_of(
        "I ran it \u2014 once at home, once at work \u2014 and it held both times! " * 9
    )
    voice = Voice("own", dashes, familiar=frozenset({"robust"}))
    for said in ("It works!", "I run it \u2014 every night.", "I built a robust check."):
        assert habits_in(said) and habits_in(said, voice=voice) == []
    # A phrase from every other letter is one in anybody's.
    assert habits_in("I'm a proven team player.", voice=voice)


def test_words_that_someone_never_uses() -> None:
    voice = Voice(avoided=("basically", "deliver"))
    [habit] = habits_in("It basically stops the run.", voice=voice)
    assert str(habit) == "\u201cbasically\u201d: You said that you never use this."
    assert habits_in("It delivered the numbers.", voice=voice)
    assert habits_in("It stops the run.", voice=voice) == []


def test_a_formal_letter_writes_words_out() -> None:
    [habit] = habits_in("I haven't used Kafka yet.", voice=Voice("formal"))
    assert habit.what == "\u201chaven't\u201d" and "\u201chave not\u201d" in habit.say
    assert habits_in("I have not used Kafka yet.", voice=Voice("formal")) == []


def test_a_passage_isnt_taken_over() -> None:
    voice = own(CHATTY)
    [habit] = habits_in("I just had to put them on a map for the shops.", voice=voice)
    assert "word for word from the sample" in habit.say


def test_a_letter_may_begin_with_their_work() -> None:
    """What leads over to the reader at the end of the paragraph goes nowhere otherwise."""
    text = (
        "At Kuura I run forty Airflow pipelines every night, and they fill the reports that the "
        "sales team reads in the morning. Your payment events have to be on time too."
    )
    other = "You run card payments for banks and fintechs."
    begun = f"{text.split('. ')[0]}. {other}\n\nBefore that I built REST APIs in Kotlin at Loimu."
    assert review(begun, grounds()).could_be_plainer == 1
    assert review(begun, grounds(), opens="work").could_be_plainer == 0


# Which tone suits an ad

ENOUGH = "We build a service that people use every day, and you'd look after one part of it. " * 6


@pytest.mark.parametrize(
    ("title", "company", "text", "tone"),
    [
        ("Data Engineer", "Tulva Payments", ENOUGH, "plain"),
        ("Data Engineer", "University of Tuira", ENOUGH, "formal"),
        ("Data Engineer", "Kuusamon kaupunki", ENOUGH, "formal"),
        ("Head of Data", "Tulva Payments", ENOUGH, "confident"),
        ("Account Executive", "Tulva Payments", ENOUGH, "confident"),
        ("Customer Success Manager", "Tulva Payments", ENOUGH, "warm"),
        ("Data Engineer", "Tulva Payments", "We're growing! You'll love it! " * 20, "lively"),
        ("Data Engineer", "Tulva Payments",
         "The successful applicant shall hold a degree. The applicant's employment relationship "
         "begins in May. " * 8, "formal"),
        ("Data Engineer", "Tulva Payments",
         "You build tools for nurses, and the patients they look after. " * 10, "warm"),
        # Too little to go by.
        ("Data Engineer", "Tulva Payments", "We're growing! You'll love it!", "plain"),
    ],
)  # fmt: skip
def test_the_tone_that_suits_an_ad(title: str, company: str, text: str, tone: str) -> None:
    found = suggested(title, company, text)
    assert found.tone == tone and found.why.endswith(".")

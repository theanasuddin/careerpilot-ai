"""The letters that a model learns a tone from. It takes over whatever they do, so they have to
pass every check that its own letters go through."""

import re
from itertools import combinations

import pytest

from landswell.letters.claims import Entry, Grounds
from landswell.letters.instructions import for_a_fix, for_a_letter, for_an_answer, letter_shape
from landswell.letters.review import review
from landswell.letters.text import contracted, lines_of, sentences_of, words_in, written_out
from landswell.llm.grounding import Line, skills_in
from landswell.voice.tones import OPENINGS, PLANS, SAID, TONES, Opening, ToneName
from landswell.voice.voice import Voice

# What the two employers say about themselves and the job.
ADS = (
    ("Our Airflow brings the stock numbers to 80 shops before their doors open.",
     "Build pages for the staff in the shops"),
    ("We plan the shifts of nurses, and link our calendar with the hospitals' own.",
     "Tell people when a shift has no nurse"),
)  # fmt: skip


def known(number: int, *, said: bool = False) -> Grounds:
    """The ad and the profile that one of the plans was made from."""
    plan = PLANS[number]
    theirs = tuple(Line(text) for text in ADS[number])
    parts = [part.partition(": ")[2] for part in plan.split("\n")]
    mine = tuple(Line(line) for part in parts for line in re.split(r"(?<=[.)]) ", part))
    dated = re.findall(r"\(([^()]+), ((?:since )?(?:\w+ )?20\d\d)\)", plan)
    return Grounds(
        ad=theirs,
        whole_ad=theirs,
        profile=mine,
        whole_profile=mine,
        own=(Line(SAID[number], "Said about this job"),) if said else (),
        skills=skills_in(plan) - skills_in("Snowflake"),
        years=3.0,
        entries=tuple(Entry(name, (), (), when=when, began=2.5) for name, when in dated),
    )


@pytest.mark.parametrize("opens", OPENINGS)
@pytest.mark.parametrize("name", TONES)
def test_the_letters_keep_to_their_plans(name: ToneName, opens: Opening) -> None:
    """With a guess in one of them, a model's letters had some too."""
    for number, letter in enumerate(TONES[name].letters):
        text = letter.text(opens)
        grounds = known(number, said=opens == "reason")
        found = review(text, grounds, voice=Voice(name), opens=opens).sentences
        assert [doubt for each in found for doubt in each.doubts] == []
        assert [str(habit) for each in found for habit in each.habits] == []
        assert 115 < words_in(text) < 215


@pytest.mark.parametrize("name", TONES)
def test_a_tone_says_ive_or_i_have(name: ToneName) -> None:
    tone = TONES[name]
    say = contracted if tone.contracts else written_out
    for letter in tone.letters:
        for opens in OPENINGS:
            for line in lines_of(letter.text(opens)):
                assert [say(sentence) for sentence in line.sentences] == list(line.sentences)
        assert Voice(name).said("I haven't used it.") == say("I haven't used it.")


def test_every_tone_tells_the_same_two_stories() -> None:
    """Only how it's said differs, so that's what a model hears."""
    for number, letters in enumerate(zip(*(tone.letters for tone in TONES.values()), strict=True)):
        there = [set(re.findall(r"\b(?:Airflow|dbt|Snowflake|Java|React|S3)\b", each.text("them")))
                 for each in letters]  # fmt: skip
        assert all(each == there[0] for each in there), number
    # A plain sentence can be the same in two of them. A whole letter can't.
    ten = [set(sentences_of(letter.text("them").replace("\n\n", " ")))
           for tone in TONES.values() for letter in tone.letters]  # fmt: skip
    shared = [len(one & other) for one, other in combinations(ten, 2)]
    assert max(shared) <= 3


# What a model is told


def test_the_instructions_have_the_tone_and_the_opening() -> None:
    for name, tone in TONES.items():
        for opens in OPENINGS:
            told = for_a_letter(Voice(name), opens)
            assert all(letter.text(opens) in told for letter in tone.letters)
            assert ("SAID ABOUT THIS JOB" in told) == (opens == "reason")
            assert "{" not in told.replace("{shape}", "")
        assert tone.sound[-1] in for_an_answer(Voice(name), 80)


def test_each_opening_has_its_own_first_paragraph() -> None:
    shapes = {
        opens: letter_shape(opens=opens, short=False, gap=True, may_confess=False)
        for opens in OPENINGS
    }
    firsts = {shape.split("\n2. ")[0] for shape in shapes.values()}
    assert len(firsts) == 3
    # Everything after that is the same for all of them.
    assert len({shape.split("\n2. ")[1] for shape in shapes.values()}) == 1
    assert "{" not in "".join(shapes.values())


def test_a_sentence_thats_written_again_sounds_like_the_others() -> None:
    assert "has its own way to sound" not in for_a_fix(Voice())
    formal = for_a_fix(Voice("formal"))
    assert all(line in formal for line in TONES["formal"].sound)

from careerpilot.core import limits
from careerpilot.core.limits import Limiter


class Clock:
    now = 100.0

    def __call__(self) -> float:
        return self.now


def test_so_many_times_in_so_many_seconds() -> None:
    clock = Clock()
    limiter = Limiter(2, 60, clock)
    assert limiter.wait_for("one") == 0
    clock.now += 10
    assert limiter.wait_for("one") == 0
    clock.now += 20
    # The first of them counts for another half minute.
    assert limiter.wait_for("one") == 30
    assert limiter.wait_for("other") == 0
    clock.now += 30
    assert limiter.wait_for("one") == 0
    # One that was refused didn't count.
    assert limiter.wait_for("one") == 10


def test_it_forgets_the_ones_that_went_quiet(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(limits, "MOST_KNOWN", 2)
    limiter = Limiter(1, 60, Clock())
    for who in ("one", "two", "three"):
        assert limiter.wait_for(who) == 0
    assert limiter.wait_for("three") and not limiter.wait_for("one")

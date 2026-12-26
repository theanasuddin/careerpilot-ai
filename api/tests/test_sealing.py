"""What's locked opens for the server that locked it, and for nobody else."""

import uuid

import pytest
from pydantic import SecretStr

from landswell.core.config import Settings
from landswell.core.sealing import CannotOpen, can_seal, seal, unseal

KEY = "sk-or-v1-made-up"
MIRA, SAMI = uuid.uuid4(), uuid.uuid4()


def settings(**secrets: str) -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        **{name: SecretStr(secret) for name, secret in secrets.items()},  # type: ignore[arg-type]
    )


def test_what_goes_in_comes_out() -> None:
    server = settings(sealing_secret="long and random")
    sealed = seal(server, KEY, MIRA)
    assert unseal(server, sealed, MIRA) == KEY
    assert KEY.encode() not in sealed
    # The same key looks different every time, so nobody sees that two people share one.
    assert seal(server, KEY, MIRA) != sealed


def test_it_opens_for_one_person_only() -> None:
    server = settings(sealing_secret="long and random")
    with pytest.raises(CannotOpen):
        unseal(server, seal(server, KEY, MIRA), SAMI)


def test_a_change_of_secrets() -> None:
    before = settings(groq_api_key="gsk_1")
    sealed = seal(before, KEY, MIRA)
    # A better one was added. What's there still opens, and what's new takes the better one.
    both = settings(groq_api_key="gsk_1", sealing_secret="long and random")
    assert unseal(both, sealed, MIRA) == KEY
    with pytest.raises(CannotOpen):
        unseal(before, seal(both, KEY, MIRA), MIRA)
    with pytest.raises(CannotOpen):
        unseal(settings(groq_api_key="gsk_2"), sealed, MIRA)


def test_what_was_changed_on_the_way_does_not_open() -> None:
    server = settings(sealing_secret="long and random")
    sealed = seal(server, KEY, MIRA)
    for broken in (b"", sealed[:10], sealed[:-1] + b"?", b"\x02" + sealed[1:]):
        with pytest.raises(CannotOpen):
            unseal(server, broken, MIRA)


def test_a_server_without_a_secret_keeps_no_keys() -> None:
    assert not can_seal(settings())
    assert can_seal(settings(cloudflare_api_token="cf"))

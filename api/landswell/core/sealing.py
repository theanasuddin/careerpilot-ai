"""Locking what people trust us with, such as the key to an account they have somewhere else.

The database only holds it locked, and the secret that opens it is one of the server's own
variables. So a copy of the database gives nobody a key. Each is locked for one person: put next
to someone else's name, it doesn't open either.
"""

import hashlib
import os
import uuid

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from landswell.core.config import Settings

# Everything that's locked begins with how it was done and which secret it took.
_HOW = b"\x01"
_SECRET, _NONCE = 4, 12


class CannotOpen(Exception):
    """The secret has changed since, or it was locked for someone else."""


def can_seal(settings: Settings) -> bool:
    return bool(settings.sealing_secrets)


def seal(settings: Settings, text: str, whose: uuid.UUID) -> bytes:
    key = _keys(settings)[0]
    head, nonce = _head(key), os.urandom(_NONCE)
    return head + nonce + AESGCM(key).encrypt(nonce, text.encode(), head + whose.bytes)


def unseal(settings: Settings, sealed: bytes, whose: uuid.UUID) -> str:
    """Raises CannotOpen."""
    start = len(_HOW) + _SECRET
    head, nonce, locked = sealed[:start], sealed[start : start + _NONCE], sealed[start + _NONCE :]
    for key in _keys(settings):
        if _head(key) == head:
            try:
                return AESGCM(key).decrypt(nonce, locked, head + whose.bytes).decode()
            except (InvalidTag, ValueError) as exc:
                raise CannotOpen from exc
    raise CannotOpen


def _keys(settings: Settings) -> list[bytes]:
    """A key of our own from each secret, which says nothing about the secret itself."""
    return [
        HKDF(SHA256(), length=32, salt=None, info=b"landswell: sealing").derive(secret.encode())
        for secret in settings.sealing_secrets
    ]


def _head(key: bytes) -> bytes:
    return _HOW + hashlib.sha256(b"which one: " + key).digest()[:_SECRET]

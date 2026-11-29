"""The meta commands of memcached both sides send, and how an answer reads: no I/O here.

Every key goes as base64 with the b flag, so any text is a key; memcached takes 250 bytes of the
encoded key at most, so a longer key goes as a digest of it.
"""

from __future__ import annotations

import base64
import hashlib
import math
from dataclasses import dataclass
from typing import Final

from pashe.errors import BackendError, ValueTooLargeError

_MAX_KEY_BYTES: Final = 186  # base64 of 187 bytes is 252, past the 250 memcached takes
# A digest starts with a byte no key of text starts with, so it can't be taken for a short key
_DIGEST_MARK: Final = b"\x00"
_DIGEST_BYTES: Final = 32
_MAX_RELATIVE_TTL_SECONDS: Final = 2_592_000  # 30 days: memcached reads a longer TTL as a Unix time
_NO_EXPIRY: Final = b"-1"  # what the t flag returns for an item with no TTL
# The clock of memcached ticks once a second, so an item of T1 may expire the moment after it is
# stored: a TTL goes one second longer, and the t flag reads one second shorter
_TICK_SECONDS: Final = 1

NO_OP: Final = b"mn\r\n"

# The answers of memcached by their codes
DONE: Final = b"HD"  # stored, deleted, or found by an mg without v
VALUE: Final = b"VA"
MISS: Final = b"EN"
NOT_STORED: Final = b"NS"  # an add over a key that holds a value
EXISTS: Final = b"EX"  # a CAS token that no longer matches
NOT_FOUND: Final = b"NF"  # a CAS or a delete over a key that holds nothing
NO_OP_DONE: Final = b"MN"
KNOWN: Final = frozenset((DONE, VALUE, MISS, NOT_STORED, EXISTS, NOT_FOUND, NO_OP_DONE))


def get(key: str, flags: bytes) -> bytes:
    """An mg of key with flags, such as b"v c" for the value and its CAS token."""
    return b"mg %b b %b\r\n" % (_encoded(key), flags)


def store(
    key: str,
    value: bytes,
    flags: bytes,
) -> bytes:
    """An ms of value under key with flags, such as b"T60 ME" to add it for a minute."""
    return b"ms %b %d b %b\r\n%b\r\n" % (_encoded(key), len(value), flags, value)


def delete(key: str, flags: bytes = b"") -> bytes:
    """An md of key with flags, such as b"C42" to delete it only if its CAS token is 42."""
    return b"md %b b %b\r\n" % (_encoded(key), flags)


def ttl_flag(ttl: float | None, now: float) -> bytes:
    """The T flag for at least ttl seconds from now, in whole ones and one tick more; None never expires.

    Past 30 days memcached reads the number as a Unix time, so such a TTL goes as one.
    """
    if ttl is None:
        return b"T0"
    seconds = math.ceil(ttl) + _TICK_SECONDS
    if seconds > _MAX_RELATIVE_TTL_SECONDS:
        return b"T%d" % (math.ceil(now + ttl) + _TICK_SECONDS)
    return b"T%d" % seconds


def read_header(line: bytes) -> tuple[Answer, int | None]:  # noqa: WPS238 - an error of its own for each kind of answer
    """The answer a line starts, and the size of the value that follows it, for a VA.

    A value too large is ValueTooLargeError, another SERVER_ERROR BackendError; a command memcached
    refused as malformed is a bug of pashe, a RuntimeError.
    """
    if not line.endswith(b"\r\n"):
        msg = "memcached: the connection closed in the middle of an answer"
        raise BackendError(msg)

    code, *tokens = line[:-2].split(b" ")
    text = line[:-2].decode(errors="replace")
    if code == b"SERVER_ERROR" and b"too large" in line:  # over the item size memcached runs with, -I
        raise ValueTooLargeError(None, None)
    if code == b"SERVER_ERROR":
        msg = f"memcached: {text}"
        raise BackendError(msg)
    if code in {b"CLIENT_ERROR", b"ERROR"}:
        msg = f"memcached refused a command of pashe: {text}"
        raise RuntimeError(msg)

    if code == VALUE:
        size, *tokens = tokens
        return Answer(code=code, flags=_flags(tokens)), int(size)
    return Answer(code=code, flags=_flags(tokens)), None


@dataclass(frozen=True, slots=True, kw_only=True)
class Answer:
    """One answer of memcached: its code, such as HD or EN, its flags, and the value of a VA."""

    code: bytes
    flags: dict[bytes, bytes]
    value: bytes | None = None

    @property
    def cas(self) -> int:
        """The CAS token, which the c flag asks for."""
        return int(self.flags[b"c"])

    @property
    def seconds_left(self) -> float:
        """The seconds left of the TTL pashe asked for, which the t flag reads; math.inf for none."""
        left = self.flags[b"t"]
        return math.inf if left == _NO_EXPIRY else float(max(0, int(left) - _TICK_SECONDS))


def _flags(tokens: list[bytes]) -> dict[bytes, bytes]:
    return {token[:1]: token[1:] for token in tokens}


def _encoded(key: str) -> bytes:
    raw = key.encode()
    if len(raw) > _MAX_KEY_BYTES:
        raw = _DIGEST_MARK + hashlib.blake2b(raw, digest_size=_DIGEST_BYTES).digest()
    return base64.b64encode(raw)

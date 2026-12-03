"""The meta commands of memcached both sides send, and how a response reads: no I/O here.

Every key goes as base64 with the b flag, so any text is a key; memcached takes 250 bytes of the
encoded key at most, so a longer key goes as a digest of it.
"""

from __future__ import annotations

import base64
import enum
import hashlib
import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, final
from urllib.parse import unquote_to_bytes

from pashe.errors import BackendError, EntryTooLargeError

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

NO_OP: Final = b"mn\r\n"
# One line for every key the server holds, walking its hash table: so a key read often is seen once too
DUMP_KEYS: Final = b"lru_crawler metadump hash\r\n"


_MAX_KEY_BYTES: Final = 186  # base64 of 187 bytes is 252, past the 250 memcached takes
# The digest of a long key comes after a byte no key of text holds, so it can't be taken for a short key
_DIGEST_MARK: Final = b"\x00"
_DIGEST_BYTES: Final = 32
# The start of a long key stays readable before its digest, so delete_all tells which start it has
_READABLE_BYTES: Final = _MAX_KEY_BYTES - len(_DIGEST_MARK) - _DIGEST_BYTES
_DUMP_END: Final = b"END\r\n"
_DUMP_STARTED: Final = b"OK\r\n"  # what newer servers answer before the keys
_DUMP_KEY: Final = b"key="
_MAX_RELATIVE_TTL_SECONDS: Final = 2_592_000  # 30 days: memcached reads a longer TTL as a Unix time
_NO_EXPIRY: Final = b"-1"
# The clock of memcached ticks once a second, so an item of T1 may expire the moment after it is
# stored: a TTL goes one second longer, and the t flag reads one second shorter
_TICK_SECONDS: Final = 1


@final
@enum.unique
class Code(bytes, enum.Enum):
    """The code a response of memcached starts with."""

    DONE = b"HD"  # stored, deleted, or found by an mg without v
    VALUE = b"VA"
    MISS = b"EN"
    NOT_STORED = b"NS"  # an add over a key that holds a value
    EXISTS = b"EX"  # a CAS token that no longer matches
    NOT_FOUND = b"NF"  # a CAS or a delete over a key that holds nothing
    NO_OP_DONE = b"MN"


@dataclass(frozen=True, slots=True, kw_only=True)
class Response:
    """One response of memcached: its code, its flags, and the value of a VA."""

    code: Code
    flags: Mapping[bytes, bytes]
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


def delete_stored(stored: bytes) -> bytes:
    """An md of a key as the server stores it, as a dump of its keys gives it."""
    return b"md %b b\r\n" % base64.b64encode(stored)


def starts_with(stored: bytes, start: str) -> bool:
    """Whether the key stored as stored starts with start.

    A long key keeps only its start readable: a start longer than that matches by its own start, so
    delete_all deletes more rather than less, and spares more by but.
    """
    wanted = start.encode()
    if len(stored) == _MAX_KEY_BYTES and stored[_READABLE_BYTES : _READABLE_BYTES + 1] == _DIGEST_MARK:
        return stored[:_READABLE_BYTES].startswith(wanted[:_READABLE_BYTES])
    return stored.startswith(wanted)


def parse_dump_line(line: bytes) -> bytes | DumpEnd:
    """The key, as the server stores it, of a line of DUMP_KEYS; b"" for a line with none.

    A server that refuses the command, as one run with no_lru_crawler, or a connection that closes, raises BackendError.
    """
    if line == _DUMP_END:
        return DumpEnd.END
    if line.startswith(b"BUSY"):
        return DumpEnd.BUSY
    if line == _DUMP_STARTED:
        return b""
    if line.startswith(_DUMP_KEY):
        return unquote_to_bytes(line[len(_DUMP_KEY) :].split(b" ", 1)[0])
    answer = line.decode(errors="replace").strip() or "the connection closed"
    msg = f"memcached: can't list its keys: {answer}"
    raise BackendError(msg)


@final
class DumpEnd(enum.Enum):
    """What ends the lines of a dump of the keys."""

    END = enum.auto()  # every key is listed
    BUSY = enum.auto()  # another dump runs: one runs at a time on a server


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


def parse_header(line: bytes) -> tuple[Response, int | None]:  # noqa: WPS238 - an error of its own for each kind of response
    """The response a line starts, and the size of the value that follows it, for a VA.

    A value too large is EntryTooLargeError, another SERVER_ERROR BackendError; a command memcached
    refused as malformed, or a code pashe doesn't know, is a bug of pashe, a RuntimeError.
    """
    if not line.endswith(b"\r\n"):
        msg = "memcached: the connection closed in the middle of a response"
        raise BackendError(msg)

    code, *tokens = line[:-2].split(b" ")
    text = line[:-2].decode(errors="replace")
    # over the item size memcached runs with, -I
    if code == b"SERVER_ERROR" and b"too large" in line:
        raise EntryTooLargeError(None, None)
    if code == b"SERVER_ERROR":
        msg = f"memcached: {text}"
        raise BackendError(msg)
    if code in {b"CLIENT_ERROR", b"ERROR"}:
        msg = f"memcached: refused a command of pashe: {text}"
        raise RuntimeError(msg)

    try:
        known = Code(code)
    except ValueError:
        msg = f"memcached: answered {code!r}, which pashe doesn't know"
        raise RuntimeError(msg) from None

    if known is Code.VALUE:
        size, *tokens = tokens
        return Response(code=known, flags=_flags(tokens)), int(size)
    return Response(code=known, flags=_flags(tokens)), None


def _encoded(key: str) -> bytes:
    raw = key.encode()
    if len(raw) > _MAX_KEY_BYTES:
        raw = raw[:_READABLE_BYTES] + _DIGEST_MARK + hashlib.blake2b(raw, digest_size=_DIGEST_BYTES).digest()
    return base64.b64encode(raw)


def _flags(tokens: Iterable[bytes]) -> dict[bytes, bytes]:
    return {token[:1]: token[1:] for token in tokens}

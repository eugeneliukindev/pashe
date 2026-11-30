"""What the cache keeps under a key, its bytes in a backend, and what a call reads there."""

from __future__ import annotations

import enum
import functools
import struct
from typing import TYPE_CHECKING, Final, NamedTuple, final, override

from pashe.errors import CodecError
from pashe.hooks import CacheStatus

if TYPE_CHECKING:
    from pashe._internal.cache.generations import Generations


@final
class Entry(NamedTuple):
    stale_at: float
    load_seconds: float
    negative: bool
    compressed: bool
    type_fingerprint: int
    payload: bytes

    @override
    def __repr__(self) -> str:
        """The payload by its length: its bytes are too long to read in a repr."""
        fields = f"stale_at={self.stale_at}, load_seconds={self.load_seconds}, negative={self.negative}, compressed={self.compressed}"
        return f"Entry({fields}, type_fingerprint={self.type_fingerprint}, payload=<{len(self.payload)} bytes>)"


@final
class Stored[R](NamedTuple):
    # an entry read from the backend, with its result
    entry: Entry
    result: R


@final
class Encoded(NamedTuple):
    # an entry to store: fresh for so long, and kept for longer, while a window of Stale may answer with it
    entry: Entry
    fresh_seconds: float
    storage_seconds: float


@final
class Place(enum.Enum):
    # where an entry was read, and where the result of a load after it goes; FALLBACK: the backend failed
    BACKEND = enum.auto()
    FALLBACK = enum.auto()


@final
class OnOutage(enum.Enum):
    # what a read does when the backend fails and the cache has no fallback
    RAISE = enum.auto()  # read by hand: there is no load to answer with
    WORK_AROUND = enum.auto()  # on the way of a call: tell the hooks, find nothing, the load answers


@final
class Lookup(NamedTuple):
    # What a call found under its key: an entry the generations of its tags still match, or none.
    # A load after it stores with these generations, so a tag invalidated meanwhile makes it a miss.
    key: str
    entry: Entry | None
    tag_generations: Generations = ()
    place: Place = Place.BACKEND

    @property
    def fresh_status(self) -> CacheStatus:
        """The status of a fresh answer from this entry."""
        return CacheStatus.FALLBACK if self.place is Place.FALLBACK else CacheStatus.HIT


def pack(entry: Entry, tag_generations: Generations) -> bytes:
    """The bytes of entry, stored under tag_generations: a header, the generations, then the payload of the codec."""
    flags = _NEGATIVE * entry.negative | _COMPRESSED * entry.compressed
    count = len(tag_generations)
    header = _HEADER.pack(entry.stale_at, entry.load_seconds, flags, entry.type_fingerprint, count)
    return _VERSION + header + _generations(count).pack(*tag_generations) + entry.payload


def unpack(raw: bytes) -> tuple[Entry, Generations]:
    """The entry of these bytes, and the generations it was stored under.

    CodecError when they are cut short or of another format.
    """
    if not raw.startswith(_VERSION):
        msg = "not a cached result of this format"
        raise CodecError(msg)
    try:
        stale_at, load_seconds, flags, type_fingerprint, count = _HEADER.unpack_from(raw, len(_VERSION))  # noqa: WPS236 - the fields of the header, in its order
        tag_generations = _generations(count).unpack_from(raw, _HEADER_END)
    except struct.error as error:
        msg = "not a cached result: it is cut short"
        raise CodecError(msg) from error
    payload = raw[_HEADER_END + _generations(count).size :]
    entry = Entry(stale_at, load_seconds, bool(flags & _NEGATIVE), bool(flags & _COMPRESSED), type_fingerprint, payload)
    return entry, tag_generations


_VERSION: Final = b"\x01"  # the format, the first byte: an entry of another one is a miss
# big-endian: stale_at (d), load_seconds (f), flags (B), type_fingerprint (Q), how many tags (H)
_HEADER: Final = struct.Struct("!dfBQH")
_HEADER_END: Final = len(_VERSION) + _HEADER.size


@functools.cache
def _generations(count: int) -> struct.Struct:
    return struct.Struct(f"!{count}q")


@final
@enum.unique
class _Flag(enum.IntFlag):
    # A bit of the flags each: a new one takes a free bit, and the version stays.
    NEGATIVE = enum.auto()
    COMPRESSED = enum.auto()


# plain numbers: & of an IntFlag makes a member of the enum on every read
_NEGATIVE: Final = _Flag.NEGATIVE.value
_COMPRESSED: Final = _Flag.COMPRESSED.value

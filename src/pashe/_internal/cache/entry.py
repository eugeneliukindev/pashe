"""What the cache keeps under a key, its bytes in a backend, and what a call reads there."""

from __future__ import annotations

import enum
import functools
import struct
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Self, final, override

from pashe.errors import CodecError

if TYPE_CHECKING:
    from pashe._internal.cache.tag_versions import Validity, Versions

_FORMAT: Final = b"\x01"  # the first byte: an entry of another one is a miss
# big-endian: stale_at (d), load_seconds (f), flags (B), type_fingerprint (Q), how many tags (H)
_HEADER: Final = struct.Struct("!dfBQH")
_HEADER_END: Final = len(_FORMAT) + _HEADER.size
_VERSION_BYTES: Final = 8


@final
class EntryKind(enum.Enum):
    # what an entry keeps; NOT_FOUND: that there is no such data, and no payload
    RESULT = enum.auto()
    NOT_FOUND = enum.auto()


@final
class Place(enum.Enum):
    # where an entry was read, and where what a load after it returned goes; FALLBACK: the backend failed
    BACKEND = enum.auto()
    FALLBACK = enum.auto()


@final
class OnError(enum.Enum):
    # what is done when the backend fails and the cache has no fallback
    RAISE = enum.auto()  # by hand: there is no load to answer with
    IGNORE = enum.auto()  # on the way of a call: tell the hooks, get nothing, the load answers


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class Entry:
    stale_at: float
    load_seconds: float
    kind: EntryKind
    compressed: bool
    type_fingerprint: int
    payload: bytes

    @classmethod
    def from_bytes(cls, raw: bytes) -> tuple[Self, Versions]:
        """The entry of these bytes, and the versions of its tags it was stored under.

        CodecError when they are cut short or of another format.
        """
        if not raw.startswith(_FORMAT):
            msg = "not a cached result of this format"
            raise CodecError(msg)
        try:
            stale_at, load_seconds, flags, type_fingerprint, count = _HEADER.unpack_from(raw, len(_FORMAT))  # noqa: WPS236 - the fields of the header, in its order
            tag_versions = _versions(count).unpack_from(raw, _HEADER_END)
        except struct.error as error:
            msg = "not a cached result: it is cut short"
            raise CodecError(msg) from error
        payload = raw[_HEADER_END + _VERSION_BYTES * count :]
        entry = cls(
            stale_at=stale_at,
            load_seconds=load_seconds,
            kind=EntryKind.NOT_FOUND if flags & _NOT_FOUND else EntryKind.RESULT,
            compressed=bool(flags & _COMPRESSED),
            type_fingerprint=type_fingerprint,
            payload=payload,
        )
        return entry, tag_versions

    def to_bytes(self, tag_versions: Versions) -> bytes:
        """The bytes of the entry, stored under tag_versions: a header, the versions, then the payload of the codec."""
        flags = _NOT_FOUND * (self.kind is EntryKind.NOT_FOUND) | _COMPRESSED * self.compressed
        count = len(tag_versions)
        header = _HEADER.pack(self.stale_at, self.load_seconds, flags, self.type_fingerprint, count)
        return _FORMAT + header + _versions(count).pack(*tag_versions) + self.payload

    @override
    def __repr__(self) -> str:
        """The payload by its length: its bytes are too long to read in a repr."""
        fields = f"stale_at={self.stale_at}, load_seconds={self.load_seconds}, kind={self.kind}, compressed={self.compressed}"
        return f"Entry({fields}, type_fingerprint={self.type_fingerprint}, payload=<{len(self.payload)} bytes>)"


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class NewEntry:
    # an entry to store, made at that moment: fresh for so long, and stored for longer, while a window of Stale may answer with it
    entry: Entry
    made_at: float
    fresh_seconds: float
    storage_seconds: float


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class StoredEntry:
    # What is stored under a key: an entry, and what the versions of its tags say of it now, or none. A load after it is
    # set with these versions, so a tag invalidated meanwhile makes it a miss.
    key: str
    entry: Entry | None
    tag_versions: Versions
    validity: Validity
    place: Place


@final
@enum.unique
class _Flag(enum.IntFlag):
    # A bit of the flags each: a new one takes a free bit, and the version stays.
    NOT_FOUND = enum.auto()
    COMPRESSED = enum.auto()


# plain numbers: & of an IntFlag makes a member of the enum on every read
_NOT_FOUND: Final = _Flag.NOT_FOUND.value
_COMPRESSED: Final = _Flag.COMPRESSED.value


@functools.cache
def _versions(count: int) -> struct.Struct:
    return struct.Struct(f"!{count}q")

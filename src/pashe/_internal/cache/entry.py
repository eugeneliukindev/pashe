"""What the cache stores under a key, its bytes in a backend, and what a call reads there."""

from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Self, final, override

from pashe.errors import EntryError

if TYPE_CHECKING:
    from collections.abc import Sequence

    from pashe._internal.keys.entry_key import EntryKey

_FORMAT: Final = b"1 "  # the first word: an entry of another one is a miss
_VERSION_SEPARATOR: Final = b"."


@final
class EntryKind(enum.Enum):
    # what an entry stores; NOT_FOUND: that there is no such data, and no payload. Each by its word in the header
    RESULT = b"result"
    NOT_FOUND = b"not_found"


@final
class Packing(enum.Enum):
    # how a payload is stored: as the codec made it, or through the compressor. Each by its word in the header
    PLAIN = b"plain"
    COMPRESSED = b"compressed"


@final
class Place(enum.Enum):
    # where an entry was read, and where what a load after it returned goes; FALLBACK: the backend failed;
    # NOWHERE: the backend is up, and can't hold the version of a tag, so it holds no entry under it
    BACKEND = enum.auto()
    FALLBACK = enum.auto()
    NOWHERE = enum.auto()


@final
class OnError(enum.Enum):
    # what is done when the backend fails and the cache has no fallback
    RAISE = enum.auto()  # by hand: there is no load to answer with
    IGNORE = enum.auto()  # on the way of a call: tell the hooks, get nothing, the load answers


@final
@dataclass(slots=True, kw_only=True)  # not frozen: made on every read, and frozen takes twice as long to make
class Entry:
    stale_at: float
    load_seconds: float
    kind: EntryKind
    packing: Packing
    type_fingerprint: bytes
    payload: bytes

    @classmethod
    def from_bytes(cls, raw: bytes) -> tuple[Self, list[bytes]]:
        """The entry of these bytes, and the versions of its tags it was stored under.

        EntryError when they are cut short or of another format.
        """
        if not raw.startswith(_FORMAT):
            msg = "not a cached result of this format"
            raise EntryError(msg)
        header, _, payload = raw.partition(b"\n")
        try:
            _, stale_at, load_seconds, kind, packing, type_fingerprint, versions = header.split(b" ")  # noqa: WPS236 - the fields of the header, in its order
            return cls(
                stale_at=float(stale_at),
                load_seconds=float(load_seconds),
                kind=EntryKind(kind),
                packing=Packing(packing),
                type_fingerprint=type_fingerprint,
                payload=payload,
            ), (versions.split(_VERSION_SEPARATOR) if versions else [])
        except ValueError as error:
            msg = "not a cached result: its header is broken"
            raise EntryError(msg) from error

    def to_bytes(self, tag_versions: Sequence[bytes]) -> bytes:
        """The bytes of the entry, stored under tag_versions: a line of text, then the payload of the codec."""
        header = (
            str(self.stale_at).encode(),
            str(self.load_seconds).encode(),
            self.kind.value,
            self.packing.value,
            self.type_fingerprint,
            _VERSION_SEPARATOR.join(tag_versions),
        )
        return b"".join((_FORMAT, b" ".join(header), b"\n", self.payload))

    @override
    def __repr__(self) -> str:
        """The payload by its length: its bytes are too long to read in a repr."""
        fields = f"stale_at={self.stale_at}, load_seconds={self.load_seconds}, kind={self.kind}, packing={self.packing}"
        return f"Entry({fields}, type_fingerprint={self.type_fingerprint!r}, payload=<{len(self.payload)} bytes>)"


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class NewEntry:
    # an entry to store, made at that moment: fresh for so long, and stored for longer, while a window of Stale may answer with it
    entry: Entry
    made_at: float
    fresh_seconds: float
    lifetime_seconds: float


@final
@dataclass(slots=True, kw_only=True)  # not frozen: made on every read, and frozen takes twice as long to make
class StoredEntry:
    # What is stored under a key: an entry the versions of its tags still match, or none. A load after it is
    # set with these versions, so a tag invalidated meanwhile makes it a miss.
    entry_key: EntryKey
    entry: Entry | None
    tag_versions: Sequence[bytes]
    place: Place

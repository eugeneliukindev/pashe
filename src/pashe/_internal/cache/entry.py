"""What the cache keeps under a key, and what a call reads there."""

from __future__ import annotations

import enum
from typing import TYPE_CHECKING, NamedTuple, final, override

from pashe.hooks import CacheStatus

if TYPE_CHECKING:
    from pashe._internal.cache.generations import Generations


@final
class Stored(NamedTuple):
    # an entry with its result; its generations of tags are set where it is stored
    entry: Entry
    result: object
    fresh_seconds: float = 0
    storage_seconds: float = 0


@final
class Place(enum.Enum):
    # where an entry was read, and where the result of a load after it goes; FALLBACK: the backend failed
    BACKEND = enum.auto()
    FALLBACK = enum.auto()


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


@final
class Entry(NamedTuple):
    stale_at: float
    load_seconds: float
    negative: bool
    compressed: bool
    type_fingerprint: int
    tag_generations: Generations
    payload: bytes

    @override
    def __repr__(self) -> str:
        """The payload by its length: its bytes are too long to read in a repr."""
        fields = f"stale_at={self.stale_at}, load_seconds={self.load_seconds}, negative={self.negative}, compressed={self.compressed}"
        tags = f"type_fingerprint={self.type_fingerprint}, tag_generations={self.tag_generations}"
        return f"Entry({fields}, {tags}, payload=<{len(self.payload)} bytes>)"

"""The bytes of an entry in a backend: a header, the generations of its tags, then the payload of the codec."""

from __future__ import annotations

import struct
from typing import TYPE_CHECKING, Final

from pashe._internal.cache.entry import Entry
from pashe.errors import CodecError

if TYPE_CHECKING:
    from pashe._internal.cache.generations import Generations

_VERSION: Final = b"\x05"  # the format, the first byte: an entry of another one is a miss
# big-endian: stale_at (d), load_seconds (f), negative (?), compressed (?), type_fingerprint (Q), how many tags (H)
_HEADER: Final = struct.Struct("!df??QH")
_HEADER_END: Final = len(_VERSION) + _HEADER.size
_GENERATION_BYTES: Final = 8


def pack(entry: Entry, tag_generations: Generations) -> bytes:
    """The bytes of entry, stored under tag_generations."""
    count = len(tag_generations)
    header = _HEADER.pack(
        entry.stale_at, entry.load_seconds, entry.negative, entry.compressed, entry.type_fingerprint, count
    )
    # struct caches the formats it was given as str
    return _VERSION + header + struct.pack(f"!{count}q", *tag_generations) + entry.payload


def unpack(raw: bytes) -> Entry:
    """The entry of these bytes; CodecError when they are cut short or of another format."""
    if not raw.startswith(_VERSION):
        msg = "not a cached result of this format"
        raise CodecError(msg)
    try:
        stale_at, load_seconds, negative, compressed, type_fingerprint, count = _HEADER.unpack_from(raw, len(_VERSION))  # noqa: WPS236 - the fields of the header, in its order
        tag_generations = struct.unpack_from(f"!{count}q", raw, _HEADER_END)
    except struct.error as error:
        msg = "not a cached result: it is cut short"
        raise CodecError(msg) from error
    payload = raw[_HEADER_END + _GENERATION_BYTES * count :]
    return Entry(stale_at, load_seconds, negative, compressed, type_fingerprint, tag_generations, payload)

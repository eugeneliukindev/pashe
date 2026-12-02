"""How a result of a cached function becomes the payload of an entry, and back."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, final

from pashe._internal.cache.entry import Packing
from pashe._internal.cache.value_types import fingerprint

if TYPE_CHECKING:
    from pashe._internal.cache.encoding import Encoding
    from pashe._internal.cache.entry import Entry


@final
class ResultCodec[R]:
    # The codec, the compressor and the cipher make the payload, in this order: encrypted bytes do not shrink.
    # The fingerprint of the type tells an entry of another type.
    __slots__ = ("_encoding", "_type", "type_fingerprint")

    def __init__(self, type_: object, encoding: Encoding) -> None:
        """A type the codec cannot give back is refused."""
        encoding.codec.validate(type_)

        self._type: Any = type_
        self._encoding = encoding

        self.type_fingerprint = fingerprint(type_)

    def encode(self, result: R, key: str) -> tuple[bytes, Packing]:
        """The payload of result and how it is stored; the error of the part that refuses it. ``key``: with the prefix."""
        # A miss answers with the result itself: a type validate took comes back from the codec as it
        # went in. One left open by Any, or by no annotation, may come back as another type on a hit.
        codec, compressor, cipher = self._encoding.codec, self._encoding.compressor, self._encoding.cipher
        data, packing = codec.encode(result), Packing.PLAIN
        if len(data) >= compressor.min_bytes:
            packed = compressor.compress(data)
            if len(packed) < len(data):
                data, packing = packed, Packing.COMPRESSED
        return cipher.encrypt(data, key.encode()), packing

    def decode(self, entry: Entry, key: str) -> R:
        """The error of the part that cannot read the payload back. ``key``: as encode got it."""
        data = self._encoding.cipher.decrypt(entry.payload, key.encode())
        if entry.packing is Packing.COMPRESSED:
            data = self._encoding.compressor.decompress(data)
        result: R = self._encoding.codec.decode(data, self._type)
        return result

    def matches(self, entry: Entry) -> bool:
        """Whether entry was stored as this type: a deploy may have changed it since."""
        return entry.type_fingerprint == self.type_fingerprint

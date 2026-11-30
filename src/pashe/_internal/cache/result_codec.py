"""How a result of a cached function becomes the payload of an entry, and back."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, final

from pashe._internal.cache.entry import Packing
from pashe._internal.cache.value_types import fingerprint

if TYPE_CHECKING:
    from pashe._internal.cache.entry import Entry
    from pashe.codecs import Codec
    from pashe.compressors import Compressor


@final
class ResultCodec[R]:
    # The codec and the compressor make the payload, and the fingerprint of the type tells an entry of another type.
    __slots__ = ("_codec", "_compressor", "_type", "type_fingerprint")

    def __init__(
        self,
        type_: object,
        *,
        codec: Codec,
        compressor: Compressor,
    ) -> None:
        self._type: Any = type_
        self._codec = codec
        self._compressor = compressor

        self.type_fingerprint = fingerprint(type_)

    def encode(self, result: R) -> tuple[bytes, Packing]:
        """The payload of result and how it is kept; CodecError when the codec refuses it."""
        # A miss answers with the result itself: a type validate took comes back from the codec as it
        # went in. One left open by Any, or by no annotation, may come back as another type on a hit.
        data = self._codec.encode(result)
        if len(data) >= self._compressor.min_bytes:
            packed = self._compressor.compress(data)
            if len(packed) < len(data):
                return packed, Packing.COMPRESSED
        return data, Packing.PLAIN

    def decode(self, entry: Entry) -> R:
        """CodecError when the payload does not read back as the type."""
        data = self._compressor.decompress(entry.payload) if entry.packing is Packing.COMPRESSED else entry.payload
        result: R = self._codec.decode(data, self._type)
        return result

    def matches(self, entry: Entry) -> bool:
        """Whether entry was stored as this type: a deploy may have changed it since."""
        return entry.type_fingerprint == self.type_fingerprint

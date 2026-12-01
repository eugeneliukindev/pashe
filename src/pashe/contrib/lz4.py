"""LZ4 through cramjam: the lz4 extra."""

from __future__ import annotations

from typing import Final, final, override

from pashe._internal.checks import parse_int
from pashe.compressors import Compressor
from pashe.errors import CompressorError, MissingExtraError

try:
    import cramjam
except ModuleNotFoundError as error:
    raise MissingExtraError(__name__, "lz4", name=error.name) from error


__all__ = ["LZ4Compressor"]

_MIN_BYTES: Final = 1024  # a shorter value shrinks little for the time it costs


@final
class LZ4Compressor(Compressor):
    """LZ4: several times faster than Zstandard, and shrinks less.

    Examples:
        >>> from pashe.contrib.lz4 import LZ4Compressor
        >>> compressor = LZ4Compressor()
        >>> compressor.decompress(compressor.compress(b"pashe"))
        b'pashe'
    """

    __slots__ = ("_min_bytes",)

    def __init__(self, *, min_bytes: int = _MIN_BYTES) -> None:
        """Create the compressor.

        Args:
            min_bytes: bytes of the codec from which a value is compressed: a short value shrinks
                little and costs the time to compress it; 0 compresses every value.

        Raises:
            TypeError: min_bytes is not an int.
            InvalidOptionsError: min_bytes is negative.
        """
        self._min_bytes = parse_int(
            "LZ4Compressor.min_bytes",
            min_bytes,
            low=0,
            meaning="bytes from which a value is compressed, 0 or more",
        )

    @property
    @override
    def min_bytes(self) -> int:
        return self._min_bytes

    @override
    def compress(self, data: bytes, /) -> bytes:
        try:
            return bytes(cramjam.lz4.compress_block(data))
        except cramjam.CompressionError as error:
            msg = f"LZ4 cannot compress {len(data)} bytes"
            raise CompressorError(msg) from error

    @override
    def decompress(self, data: bytes, /) -> bytes:
        try:
            return bytes(cramjam.lz4.decompress_block(data))
        except cramjam.DecompressionError as error:
            msg = "not LZ4 data"
            raise CompressorError(msg) from error

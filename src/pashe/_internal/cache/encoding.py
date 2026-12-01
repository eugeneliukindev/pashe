"""The parts that turn a result into stored bytes: of a cache, or of one of its functions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final, final

from pashe._internal.checks import validate_type
from pashe.ciphers import Cipher, NoOpCipher
from pashe.codecs import Codec, JsonCodec
from pashe.compressors import Compressor, NoOpCompressor


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class Encoding:
    codec: Codec
    compressor: Compressor
    cipher: Cipher

    def __post_init__(self) -> None:
        validate_type("codec", self.codec, Codec)
        validate_type("compressor", self.compressor, Compressor)
        validate_type("cipher", self.cipher, Cipher)

    def override(
        self,
        *,
        codec: Codec | None,
        compressor: Compressor | None,
        cipher: Cipher | None,
    ) -> Encoding:
        """The parts given, and this encoding's in place of each None."""
        return Encoding(
            codec=self.codec if codec is None else codec,
            compressor=self.compressor if compressor is None else compressor,
            cipher=self.cipher if cipher is None else cipher,
        )


DEFAULT_ENCODING: Final = Encoding(codec=JsonCodec(), compressor=NoOpCompressor(), cipher=NoOpCipher())

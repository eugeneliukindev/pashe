"""How a result becomes the payload of an entry and back: the codec, the compressor and the cipher it goes through."""

from __future__ import annotations

from collections.abc import Sized
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final, final

from pashe._internal.cache.entry import Packing
from pashe._internal.types.results import type_fingerprint
from pashe.ciphers import Cipher, NoOpCipher
from pashe.codecs import Codec, JSONCodec
from pashe.compressors import Compressor, NoOpCompressor
from pashe.errors import CodecError

if TYPE_CHECKING:
    from pashe._internal.cache.entry import Entry


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class Encoding:
    codec: Codec
    compressor: Compressor
    cipher: Cipher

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


DEFAULT_ENCODING: Final = Encoding(codec=JSONCodec(), compressor=NoOpCompressor(), cipher=NoOpCipher())


@final
class PayloadCodec[R]:
    # The codec, the compressor and the cipher of one type of result, in this order: encrypted bytes do not shrink. A
    # miss answers with the result itself, and a hit with what the codec reads back: the two must be one type, which
    # the codec tells from the type when it can, and from the first result it stores when it cannot. The fingerprint of
    # the type tells an entry of another type.
    __slots__ = ("_checked", "_encoding", "_type", "type_fingerprint")

    def __init__(self, type_: object, encoding: Encoding) -> None:
        """A type the codec cannot give back, as far as the type alone tells, is refused with InvalidOptionsError."""
        encoding.codec.validate(type_)

        self._type: Any = type_
        self._encoding = encoding

        self.type_fingerprint = type_fingerprint(type_)
        # whether a result came back from the codec as it went in: then every other one does too
        self._checked = False

    def encode(self, result: R, key: str) -> tuple[bytes, Packing]:  # noqa: WPS210, WPS231 - read top down: the codec, its check, the compressor, the cipher
        """The payload of result and how it is packed. ``key``: as the backend stores it, which the cipher binds to.

        The error of the part that refuses it: CodecError too for a result the codec reads back as another one, such
        as a tuple as a list.
        """
        codec, compressor, cipher = self._encoding.codec, self._encoding.compressor, self._encoding.cipher
        data, packing = codec.encode(result), Packing.PLAIN
        if not self._checked:
            back = codec.decode(data, self._type)
            # Equal, or of the very type when it has no equality of its own, as an object pickle rebuilt, which equals
            # only itself. The very type, not a subclass: a subclass a codec gives back is another type.
            same_type = type(back) is type(result)  # noqa: WPS516 - as above
            if back != result and not (same_type and type(result).__eq__ is object.__eq__):
                # the types alone: a value may hold what no log should
                msg = (
                    f"{type(codec).__name__} reads a {type(result).__name__} back as another value, such as a tuple "
                    f"as a list or a dataclass as a dict, and as a {type(back).__name__}: give the cache a codec that "
                    "rebuilds its type"
                )
                raise CodecError(msg)
            # None or an empty container shows nothing of what its type holds inside: the next result checks again
            empty = isinstance(result, Sized) and not isinstance(result, str | bytes) and not len(result)
            self._checked = result is not None and not empty

        if len(data) >= compressor.min_bytes:
            packed = compressor.compress(data)
            if len(packed) < len(data):
                data, packing = packed, Packing.COMPRESSED

        return cipher.encrypt(data, key.encode()), packing

    def decode(self, entry: Entry, key: str) -> R:
        """The result entry holds; the error of the part that cannot read it back. ``key``: as encode got it."""
        data = self._encoding.cipher.decrypt(entry.payload, key.encode())
        if entry.packing is Packing.COMPRESSED:
            data = self._encoding.compressor.decompress(data)

        result: R = self._encoding.codec.decode(data, self._type)
        return result

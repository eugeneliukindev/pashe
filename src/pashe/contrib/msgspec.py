"""msgspec, which rebuilds the type it is given, as JSON or MessagePack: the msgspec extra."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, final, override

from pashe.codecs import Codec
from pashe.errors import CodecError, InvalidOptionsError, MissingExtraError

try:
    import msgspec
except ModuleNotFoundError as error:
    raise MissingExtraError(__name__, "msgspec", name=error.name) from error

if TYPE_CHECKING:
    from collections.abc import Callable

    type _Decoder = msgspec.json.Decoder[Any] | msgspec.msgpack.Decoder[Any]


__all__ = ["MsgspecJSONCodec", "MsgspecMsgpackCodec"]


class _BaseMsgspecCodec(Codec):
    """What both formats of msgspec share: a decoder for each type, and which msgspec errors are CodecErrors.

    msgspec rebuilds dataclasses, TypedDict, msgspec.Struct, datetimes, UUIDs, enums and more.
    """

    __slots__ = ("_decoders", "_encode", "_make_decoder", "_name")

    def __init__(
        self,
        name: str,
        encode: Callable[[object], bytes],
        make_decoder: Callable[[object], _Decoder],
    ) -> None:
        """``make_decoder``: the decoder of msgspec for a type, with the dec_hook of the codec."""
        self._name = name
        self._encode = encode
        self._make_decoder = make_decoder
        self._decoders: dict[object, _Decoder] = {}

    @override
    def encode(self, value: object, /) -> bytes:
        try:
            return self._encode(value)
        except (TypeError, msgspec.EncodeError) as error:
            msg = f"cannot encode {type(value).__name__} as {self._name}"
            raise CodecError(msg) from error

    @override
    def validate(self, type_: object, /) -> None:
        """Refuse a type msgspec supports in no way; a class it doesn't know, it refuses as it encodes one."""
        self._decoder(type_)

    @override
    def decode[T](self, data: bytes, type_: type[T], /) -> T:
        try:
            decoded: T = self._decoder(type_).decode(data)
        except (
            msgspec.DecodeError,
            UnicodeDecodeError,
        ) as error:
            msg = f"cannot decode {self._name} as {type_!r}"
            raise CodecError(msg) from error
        return decoded

    def _decoder(self, type_: object) -> _Decoder:
        """The decoder of type_, built once: msgspec reads the type as it builds it."""
        decoder = self._decoders.get(type_)
        if decoder is None:
            try:
                decoder = self._make_decoder(type_)
            except TypeError as error:
                msg = f"{type(self).__name__} cannot rebuild {type_!r}: {error}"
                raise InvalidOptionsError(msg) from error
            self._decoders[type_] = decoder
        return decoder


@final
class MsgspecJSONCodec(_BaseMsgspecCodec):
    """msgspec as JSON: rebuilds dataclasses, TypedDict, msgspec.Struct, datetimes, UUIDs, enums and more.

    It writes NaN and infinity as null, as JSON has neither: MsgspecMsgpackCodec keeps them.

    Examples:
        >>> from dataclasses import dataclass
        >>> from pashe.contrib.msgspec import MsgspecJSONCodec
        >>> @dataclass
        ... class User:
        ...     id: int
        >>> codec = MsgspecJSONCodec()
        >>> codec.decode(codec.encode(User(1)), User)
        User(id=1)
    """

    __slots__ = ()

    def __init__(
        self,
        *,
        enc_hook: Callable[[Any], Any] | None = None,
        dec_hook: Callable[[type, Any], Any] | None = None,
    ) -> None:
        """Create the codec.

        Args:
            enc_hook: turns a value msgspec cannot write into one it can, such as a Decimal into a str;
                as msgspec takes it.
            dec_hook: rebuilds such a value as the type the result names, ``dec_hook(type_, value)``;
                as msgspec takes it.
        """
        super().__init__(
            "JSON",
            msgspec.json.Encoder(enc_hook=enc_hook).encode,
            lambda type_: msgspec.json.Decoder(type_, dec_hook=dec_hook),
        )


@final
class MsgspecMsgpackCodec(_BaseMsgspecCodec):
    """msgspec as MessagePack, smaller and faster than JSON: rebuilds dataclasses, TypedDict, msgspec.Struct, datetimes, UUIDs, enums and more.

    Examples:
        >>> from dataclasses import dataclass
        >>> from pashe.contrib.msgspec import MsgspecMsgpackCodec
        >>> @dataclass
        ... class User:
        ...     id: int
        >>> codec = MsgspecMsgpackCodec()
        >>> codec.decode(codec.encode(User(1)), User)
        User(id=1)
    """

    __slots__ = ()

    def __init__(
        self,
        *,
        enc_hook: Callable[[Any], Any] | None = None,
        dec_hook: Callable[[type, Any], Any] | None = None,
    ) -> None:
        """Create the codec.

        Args:
            enc_hook: turns a value msgspec cannot write into one it can, such as a Decimal into a str;
                as msgspec takes it.
            dec_hook: rebuilds such a value as the type the result names, ``dec_hook(type_, value)``;
                as msgspec takes it.
        """
        super().__init__(
            "MessagePack",
            msgspec.msgpack.Encoder(enc_hook=enc_hook).encode,
            lambda type_: msgspec.msgpack.Decoder(type_, dec_hook=dec_hook),
        )

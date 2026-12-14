"""Fast JSON encoding with meteorjson for the orjson extra."""

from __future__ import annotations

__all__ = ["OrjsonCodec"]

from typing import final, override

from pashe._internal.types.json import validate_json_type
from pashe.codecs import Codec
from pashe.errors import CodecError, MissingExtraError

try:
    import meteorjson
except ModuleNotFoundError as error:
    raise MissingExtraError(__name__, "orjson", name=error.name) from error


@final
class OrjsonCodec(Codec):
    """Encode JSON with meteorjson and read back the same types as JSONCodec.

        meteorjson also writes dataclasses and datetimes, but reads them back as dict and str. It writes
        NaN and infinity as null, which reads back as None, where JSONCodec refuses to store them.

    Examples:
        >>> from pashe.contrib.orjson import OrjsonCodec
        >>> codec = OrjsonCodec()
        >>> codec.decode(codec.encode({"id": 1}), dict)
        {'id': 1}
    """

    __slots__ = ()

    @override
    def encode(self, value: object, /) -> bytes:
        try:
            return meteorjson.dumps(value)
        except TypeError as error:
            # meteorjson.JSONEncodeError is a TypeError
            msg = f"cannot encode {type(value).__name__} as JSON"
            raise CodecError(msg) from error

    @override
    def validate(self, type_: object, /) -> None:
        # it writes a dataclass, and reads it back as a dict
        validate_json_type("OrjsonCodec", type_)

    @override
    def decode[T](self, data: bytes, type_: type[T], /) -> T:
        try:
            decoded: T = meteorjson.loads(data)
        except meteorjson.JSONDecodeError as error:
            msg = "not JSON"
            raise CodecError(msg) from error
        return decoded

"""Formats that turn values into bytes and back.

JSONCodec, the default, BytesCodec and PickleCodec need nothing. The others live in pashe.contrib, a
module per extra; importing one without its extra raises MissingExtraError with the command
that installs it::

    from pashe.contrib.msgspec import MsgspecJSONCodec  # pip install "pashe[msgspec]"
"""

from __future__ import annotations

__all__ = ["BytesCodec", "Codec", "JSONCodec", "PickleCodec"]

import hashlib
import hmac
import json
import pickle
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Any, Final, final, override

from pashe._internal.checks import parse_old_secrets, parse_secret
from pashe._internal.types.json import validate_json_type
from pashe.errors import CodecError, InvalidOptionsError

if TYPE_CHECKING:
    from collections.abc import Sequence


_BYTES_MARK: Final = b"bytes:"  # in front of a value: what another codec or a cipher wrote does not pass for one
_JSON_ENCODER: Final = json.JSONEncoder(separators=(",", ":"), ensure_ascii=False, allow_nan=False)
_JSON_DECODER: Final = json.JSONDecoder()  # json.loads of bytes would guess their encoding: pashe writes UTF-8
_SIGNATURE_SIZE: Final = hashlib.sha256().digest_size
_UNPICKLE_ERRORS: Final = (
    pickle.UnpicklingError,
    AttributeError,
    ImportError,
    EOFError,
    IndexError,
    TypeError,
    ValueError,
)


class Codec(ABC):
    """Turns a value into bytes and back: the format of what is stored.

    Examples:
        A codec of your own implements encode and decode:

        >>> import json
        >>> from pashe.codecs import Codec
        >>> class Utf8Json(Codec):
        ...     def encode(self, value, /):
        ...         return json.dumps(value).encode()
        ...
        ...     def decode(self, data, type_, /):
        ...         return json.loads(data)
    """

    __slots__ = ()

    @abstractmethod
    def encode(self, value: object, /) -> bytes:
        """Return value as bytes.

        Args:
            value: the value to store.

        Returns:
            The bytes that decode reads back.

        Raises:
            CodecError: value has a type the format cannot hold.

        Examples:
            >>> from pashe.codecs import JSONCodec
            >>> JSONCodec().encode({"id": 1})
            b'{"id":1}'
        """
        raise NotImplementedError

    @abstractmethod
    def decode[T](self, data: bytes, type_: type[T], /) -> T:
        """Return data as a value of type_, the return type of the cached function.

        The bytes do not name the type of what was stored, so type_ says what to rebuild, such
        as a dataclass from a JSON object. A codec that cannot rebuild types returns what its
        parser gives: dict, list, str, numbers, bool and None.

        Args:
            data: the bytes encode made.
            type_: the type to rebuild; ``typing.Any`` for what the parser gives.

        Returns:
            The value.

        Raises:
            CodecError: data is not of this format, or does not fit type_.

        Examples:
            >>> from pashe.codecs import JSONCodec
            >>> JSONCodec().decode(b'{"id":1}', dict)
            {'id': 1}
        """
        raise NotImplementedError

    def validate(self, type_: object, /) -> None:  # noqa: B027 - optional: a codec that rebuilds any type leaves it
        """Refuse a type the codec cannot give back, as far as the type alone tells; it takes every type by default.

        The cache calls it once with the return type, when it decorates the function, so a mistake
        such as a dataclass under JSONCodec fails at import. What the type alone does not tell, such
        as a tuple inside a list, the cache finds from the first result it stores: it reads it back,
        and a result that comes back as another one is not stored, and goes to on_error. A codec
        that cannot tell more than that leaves validate out.

        Args:
            type_: the return type of the cached function, or of an item of a batch.

        Raises:
            InvalidOptionsError: the codec reads values of type_ back as another type.

        Examples:
            >>> from dataclasses import dataclass
            >>> from pashe.codecs import JSONCodec
            >>> @dataclass
            ... class User:
            ...     id: int
            >>> JSONCodec().validate(dict[str, int])
            >>> JSONCodec().validate(User)
            Traceback (most recent call last):
            ...
            pashe.errors.InvalidOptionsError: JSONCodec reads User back as another type: ...
        """


@final
class BytesCodec(Codec):
    """bytes and str as they are, such as an image or a rendered page; str as UTF-8.

    A function whose return annotation is not exactly bytes or str is refused with
    InvalidOptionsError when it is decorated.

    Examples:
        >>> from pashe.codecs import BytesCodec
        >>> codec = BytesCodec()
        >>> codec.decode(codec.encode("<h1>Kettle</h1>"), str)
        '<h1>Kettle</h1>'
    """

    __slots__ = ()

    @override
    def encode(self, value: object, /) -> bytes:
        if isinstance(value, bytes):
            return _BYTES_MARK + value
        try:
            return _BYTES_MARK + str.encode(value)  # type: ignore[arg-type]  # a TypeError tells what is no str
        except (TypeError, UnicodeEncodeError) as error:
            msg = f"cannot encode {type(value).__name__} as bytes"
            raise CodecError(msg) from error  # noqa: WPS204 - each codec tells its own error

    @override
    def validate(self, type_: object, /) -> None:
        if type_ is not bytes and type_ is not str:
            name = getattr(type_, "__name__", type_)
            msg = f"BytesCodec stores bytes and str alone, not {name}: give the cache another codec"
            raise InvalidOptionsError(msg)

    @override
    def decode[T](self, data: bytes, type_: type[T], /) -> T:
        msg = "not what BytesCodec stored"
        if not data.startswith(_BYTES_MARK):
            raise CodecError(msg)

        value: Any = data.removeprefix(_BYTES_MARK)
        if type_ is bytes:
            return value  # type: ignore[no-any-return]  # T is bytes
        try:
            return value.decode()  # type: ignore[no-any-return]  # T is str: validate takes no third type
        except UnicodeDecodeError as error:
            raise CodecError(msg) from error


@final
class JSONCodec(Codec):
    """JSON through the json module, for values JSON holds as they are: dict, list, str, numbers, bool, None.

    It reads back what it wrote as those types, so a TypedDict works. A function that returns
    another type is refused: a dataclass or a model as its return type with InvalidOptionsError
    when it is decorated, and one inside, such as the tuples of list[tuple[int, int]] or the int
    keys of dict[int, str], from its first result, which is not stored and goes to on_error. For
    those use MsgspecJSONCodec or PydanticCodec. It is the default codec.

    Examples:
        >>> from pashe.codecs import JSONCodec
        >>> codec = JSONCodec()
        >>> codec.decode(codec.encode({"id": 1, "tags": ["a"]}), dict)
        {'id': 1, 'tags': ['a']}
    """

    __slots__ = ()

    @override
    def encode(self, value: object, /) -> bytes:
        try:
            return _JSON_ENCODER.encode(value).encode()
        except (TypeError, ValueError) as error:
            msg = f"cannot encode {type(value).__name__} as JSON"
            raise CodecError(msg) from error

    @override
    def validate(self, type_: object, /) -> None:
        validate_json_type("JSONCodec", type_)

    @override
    def decode[T](self, data: bytes, type_: type[T], /) -> T:
        try:
            decoded: T = _JSON_DECODER.decode(data.decode())
        except ValueError as error:
            # JSONDecodeError and UnicodeDecodeError are ValueErrors
            msg = "not JSON"
            raise CodecError(msg) from error
        return decoded


@final
class PickleCodec(Codec):
    """pickle: any object pickle can hold, rebuilt from the class it names; type_ is not used.

    Unpickling runs code chosen by the bytes, so whoever can write to the backend could run code
    wherever it is read. Every value is therefore signed with HMAC-SHA256 under
    secret, and a value whose signature does not match is a CodecError, never unpickled. Keep
    the secret out of the backend and the same for every cache that reads it.

    The signature covers the value, not its key: whoever writes to the backend may copy a signed
    value under another key, such as one user's result under another's. AESCipher binds each value
    to its key.

    Entries name their classes: after a class is renamed or moved, old entries are misses.
    They are readable by Python only, not by other services.

    Examples:
        A value signed under another secret, as one written by whoever got to the backend, is refused:

        >>> from pashe.codecs import PickleCodec
        >>> data = PickleCodec(secret="a secret of sixteen bytes or more").encode({"ada@example.com"})
        >>> PickleCodec(secret="another secret of sixteen bytes").decode(data, set)
        Traceback (most recent call last):
        ...
        pashe.errors.CodecError: the signature of a pickled value matches no secret
    """

    __slots__ = ("_old_secrets", "_secret")

    def __init__(
        self,
        *,
        secret: str | bytes,
        old_secrets: Sequence[str | bytes] = (),
    ) -> None:
        """Create the codec.

        Args:
            secret: the key of the signatures, the same for every cache that reads the backend
                and kept out of it; at least 16 bytes.
            old_secrets: the ones before it: values signed under them are still read. Remove one past the longest
                TTL; leave out one that leaked, as whoever has it can sign code of their own.

        Raises:
            TypeError: an argument is not of the type its annotation names.
            InvalidOptionsError: a secret is shorter than 16 bytes.

        Examples:
            >>> from pashe.codecs import PickleCodec
            >>> codec = PickleCodec(secret="a secret of sixteen bytes or more")
            >>> codec.decode(codec.encode({1, 2}), set)
            {1, 2}
            >>> old = PickleCodec(secret="the old secret of sixteen bytes")
            >>> PickleCodec(
            ...     secret="the new secret of sixteen bytes", old_secrets=["the old secret of sixteen bytes"]
            ... ).decode(old.encode({1, 2}), set)
            {1, 2}
        """
        self._old_secrets = parse_old_secrets("PickleCodec.old_secrets", old_secrets)
        self._secret = parse_secret("PickleCodec.secret", secret)

    @override
    def encode(self, value: object, /) -> bytes:
        try:
            data = pickle.dumps(value, protocol=pickle.HIGHEST_PROTOCOL)
        except (pickle.PicklingError, TypeError, AttributeError) as error:
            msg = f"cannot pickle {type(value).__name__}"
            raise CodecError(msg) from error
        return _sign(self._secret, data) + data

    @override
    def decode[T](self, data: bytes, type_: type[T], /) -> T:
        signature, payload = data[:_SIGNATURE_SIZE], data[_SIGNATURE_SIZE:]
        secrets = (self._secret, *self._old_secrets)
        if not any(hmac.compare_digest(signature, _sign(secret, payload)) for secret in secrets):
            msg = "the signature of a pickled value matches no secret"
            raise CodecError(msg)

        try:
            decoded: T = pickle.loads(payload)  # noqa: S301 - signed by our secret, checked above
        except _UNPICKLE_ERRORS as error:
            msg = "cannot unpickle the value"
            raise CodecError(msg) from error
        return decoded


def _sign(secret: bytes, data: bytes) -> bytes:
    return hmac.digest(secret, data, hashlib.sha256)

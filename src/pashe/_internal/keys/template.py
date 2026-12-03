"""The language of templates: a text with {fields}, each filled with a text that is the same in every process."""

from __future__ import annotations

import dataclasses
import datetime as dt
import decimal
import enum
import hashlib
import hmac
import json
import string
import uuid
from typing import TYPE_CHECKING, Final, Literal, final, override

from pashe.errors import InvalidOptionsError

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

_PARSER: Final = string.Formatter()
_DIGEST_BYTES: Final = 16  # 128 bits: no two values of a cache collide in practice
_COMPACT: Final = (",", ":")

# The text of these is the same in every process: no address of an object, no order of a set.
type _Conversion = Literal["r", "s"] | None  # noqa: WPS226 - of a field, {x!r} or {x!s}: a key takes no !a

_STABLE_TYPES: Final = (str, int, float, bool, type(None), dt.date, dt.time, uuid.UUID, decimal.Decimal)


@final
class Template:
    # A str.format template of a key or a tag, read and checked once, when it is made.
    __slots__ = ("_fields", "_tail", "_text", "names")

    def __init__(  # noqa: WPS210, WPS231, WPS238 - one read of a template: each field checked and numbered in place
        self,
        text: str,
        *,
        hmac_key: bytes,
        owner: str,
    ) -> None:
        """``hmac_key``: of hmac, b"" for none; ``owner``: the public class it is given to, which an error names.

        Each {field} is read with the text before it, checked, and given the function that writes its value; a bare {}
        is numbered at its position, as str.format numbers it. The text after the last field is the tail.
        """
        self._text = text

        fields: list[_Field] = []
        before = ""
        bare = 0
        for literal, field_name, spec, conversion in _PARSER.parse(text):
            if field_name is None:
                before += literal
                continue
            spec = spec or ""  # noqa: PLW2901 - none is an empty one

            # What a key takes: !r or !s, a plain spec, a digest by its name; hmac only with a secret.
            match conversion:  # noqa: WPS365 - a match narrows the str of the parser to _Conversion
                case None | "r" | "s":
                    written: _Conversion = conversion
                case _:
                    msg = f"{text!r} converts a field with !{conversion}: a key takes !r or !s"
                    raise InvalidOptionsError(msg)  # noqa: WPS204 - each refusal of a template raises its own message
            if "{" in spec:
                msg = f"{text!r} puts a field into the spec {spec!r}: a key takes a plain spec"
                raise InvalidOptionsError(msg)
            if spec not in _Digest and spec.isidentifier() and len(spec) > 1:
                digests = ", ".join(_Digest)
                msg = f"{text!r} uses {spec!r}: the digests are {digests}"
                raise InvalidOptionsError(msg)
            if spec == _Digest.HMAC and not hmac_key:
                msg = f"{text!r} uses hmac: give {owner} a hmac_key"
                raise InvalidOptionsError(msg)

            # The argument it takes: by name, by number, or a bare {} by its position; and the path into it, as user.id.
            name = field_name.partition(".")[0].partition("[")[0]
            argument: str | int = int(name) if name.isdigit() else name
            if name == "":
                argument = bare
                field_name = f"{bare}{field_name}"  # noqa: PLW2901 - the field, numbered
                bare += 1
            fields.append(
                _Field(
                    literal=before + literal,
                    field_name=field_name,
                    name=name,
                    argument=argument,
                    has_path=field_name != str(argument),
                    to_text=_field_writer(name, conversion=written, spec=spec, hmac_key=hmac_key),
                )
            )
            before = ""

        if bare and any(field.name.isdigit() for field in fields):
            msg = f"{text!r} mixes {{}} and {{0}}: str.format refuses manual and automatic field numbering"
            raise InvalidOptionsError(msg)

        self._fields = tuple(fields)
        self._tail = before
        self.names: frozenset[str] = frozenset(field.name for field in fields)

    def format(self, args: Sequence[object], kwargs: Mapping[str, object]) -> str:
        """The key or the tag: args fill {} and {0}, kwargs the fields by name."""
        text: list[str] = []
        for field in self._fields:
            # a path, such as user.id, is read by the parser of str.format
            if field.has_path:
                value = _PARSER.get_field(field.field_name, args, kwargs)[0]
            elif isinstance(field.argument, int):
                value = args[field.argument]
            else:
                value = kwargs[field.argument]

            text.append(field.literal)
            text.append(field.to_text(value))

        text.append(self._tail)
        return "".join(text)

    @property
    def text(self) -> str:
        return self._text

    @override
    def __str__(self) -> str:
        return repr(self._text)


def canonical_bytes(value: object) -> bytes:
    try:
        text = _CANONICAL.encode(value)
    except (TypeError, ValueError) as error:
        msg = f"cannot hash a {type(value).__name__} into a key: {error}"
        raise TypeError(msg) from error
    return text.encode()


@final
@enum.unique
class _Digest(enum.StrEnum):
    BLAKE2B = "blake2b"
    SHA256 = "sha256"
    HMAC = "hmac"


@final
@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class _Field:
    literal: str
    field_name: str
    name: str
    argument: str | int
    has_path: bool
    to_text: Callable[[object], str]


def _field_writer(  # noqa: WPS231 - one choice of how a field writes its value, each case read in place
    name: str,
    *,
    conversion: _Conversion,
    spec: str,
    hmac_key: bytes,
) -> Callable[[object], str]:
    """The function that writes a value of a field: a digest of it, or its text, which must be the same in every process.

    A value of a stable type is written by the spec, or as its repr for {x!r}, the way the default key writes
    arguments: an enum by its name, apart from its value, which another argument may be. Any other value raises
    TypeError, as its text may be its address in memory.
    """
    match spec:
        case _Digest.BLAKE2B:
            return lambda value: hashlib.blake2b(canonical_bytes(value), digest_size=_DIGEST_BYTES).hexdigest()
        case _Digest.SHA256:
            return lambda value: hashlib.sha256(canonical_bytes(value)).digest()[:_DIGEST_BYTES].hex()
        case _Digest.HMAC:
            return lambda value: hmac.digest(hmac_key, canonical_bytes(value), _Digest.SHA256)[:_DIGEST_BYTES].hex()
        case _:
            pass

    argument = name or "item"

    def to_text(value: object) -> str:  # noqa: WPS430 - a closure over the options of one field, as the digests above
        plain = value.value if isinstance(value, enum.Enum) else value
        if not isinstance(plain, _STABLE_TYPES) and conversion != "s":
            if conversion == "r":
                msg = (
                    f"argument {argument!r} is a {type(value).__name__}: pass key= with a template to name it,"
                    f' or to hash it, such as "{{{name}:blake2b}}"'
                )
            else:
                msg = (
                    f"a value of {type(value).__name__} has no stable text for a key: name a plain part of it,"
                    " such as {user.id}, or hash it, such as {user:blake2b}"
                )
            raise TypeError(msg)

        if conversion == "s":
            return format(str(value), spec)
        if conversion == "r":
            text = f"{type(value).__qualname__}.{value.name}" if isinstance(value, enum.Enum) else repr(value)
            return format(text, spec)
        return format(value, spec)

    return to_text


def _json_default(value: object) -> object:
    """What json writes for a value it has no form of: the canonical form of a key's digest."""
    match value:
        case _ if dataclasses.is_dataclass(value) and not isinstance(value, type):
            # one level: json walks the rest, so a cycle, as of relationships, raises instead of recursing
            return {field.name: getattr(value, field.name) for field in dataclasses.fields(value)}
        case enum.Enum():
            return value.value
        case dt.date() | dt.time():
            return value.isoformat()
        case uuid.UUID() | decimal.Decimal():
            return str(value)
        case set() | frozenset():
            return sorted(value, key=canonical_bytes)  # pyright: ignore[reportUnknownArgumentType, reportUnknownVariableType] - members of any type
        case _:
            msg = f"{type(value).__name__} has no canonical form: give the template a plain part of it"
            raise TypeError(msg)


# one encoder for every key: json.dumps with options builds a new one on each call
_CANONICAL: Final = json.JSONEncoder(
    sort_keys=True, separators=_COMPACT, ensure_ascii=False, allow_nan=False, default=_json_default
)

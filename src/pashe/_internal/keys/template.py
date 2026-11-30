"""The language of templates: a text with {fields}, each filled with a text that is the same in every process."""

from __future__ import annotations

import dataclasses
import datetime as dt
import decimal
import enum
import functools
import hashlib
import hmac
import json
import string
import uuid
from typing import TYPE_CHECKING, Final, final, override

from pashe.errors import InvalidOptionsError

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

_PARSER: Final = string.Formatter()
_DIGEST_BYTES: Final = 16  # 128 bits: no two values of a cache collide in practice
_COMPACT: Final = (",", ":")

# The text of these is the same in every process: no address of an object, no order of a set.
_STABLE_TYPES: Final = (str, int, float, bool, type(None), dt.date, dt.time, uuid.UUID, decimal.Decimal)


@final
class Template:
    # A str.format template of a key or a tag. It is read into its fields once, when it is made, and
    # checked there: each becomes a function of its value. Rendering calls them, in plain Python.
    __slots__ = ("_fields", "_tail", "_text", "names")

    def __init__(
        self,
        text: str,
        *,
        key_secret: bytes,
        owner: str,
    ) -> None:
        """``key_secret``: of hmac, b"" for none; ``owner``: the public class it is given to, which an error names."""
        self._text = text

        # Read each {field} with the text before it; the text after the last one is the tail.
        fields: list[_Field] = []
        before = ""
        for literal, field_name, spec, conversion in _PARSER.parse(text):
            if field_name is None:
                before += literal
                continue
            spec = spec or ""  # noqa: PLW2901 - none is an empty one
            _validate_field(text, spec, conversion)
            if spec == _Digest.HMAC and not key_secret:
                msg = f"{text!r} uses hmac: give {owner} a key_secret"
                raise InvalidOptionsError(msg)
            fields.append(
                _Field.of(before + literal, field_name, conversion=conversion, spec=spec, key_secret=key_secret)
            )
            before = ""

        self._fields = _numbered(text, fields)
        self._tail = before
        self.names: frozenset[str] = frozenset(field.name for field in fields)

    def render(self, args: Sequence[object], kwargs: Mapping[str, object]) -> str:
        """The key or the tag: args fill {} and {0}, kwargs the fields by name."""
        text: list[str] = []
        for field in self._fields:
            # The value of the field: an argument, or a part of it along its path, such as
            # user.id, which str.format's own parser reads.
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

    @override
    def __str__(self) -> str:
        return repr(self._text)


def canonical(value: object) -> bytes:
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
    # one {field} of a template, as Template read it
    literal: str
    field_name: str
    name: str
    argument: str | int
    has_path: bool
    to_text: Callable[[object], str]

    @classmethod
    def of(
        cls,
        literal: str,
        field_name: str,
        *,
        conversion: str | None,
        spec: str,
        key_secret: bytes,
    ) -> _Field:
        name = field_name.partition(".")[0].partition("[")[0]
        argument = int(name) if name.isdigit() else name
        to_text = _value_text(name, conversion=conversion, spec=spec, key_secret=key_secret)
        return cls(
            literal=literal,
            field_name=field_name,
            name=name,
            argument=argument,
            has_path=name != field_name,
            to_text=to_text,
        )


def _numbered(text: str, fields: list[_Field]) -> tuple[_Field, ...]:
    """The fields with each bare {} at its position, as str.format numbers them; {} and {0} together are refused."""
    if any(field.name == "" for field in fields) and any(isinstance(field.argument, int) for field in fields):
        msg = f"{text!r} mixes {{}} and {{0}}: str.format refuses manual and automatic field numbering"
        raise InvalidOptionsError(msg)

    numbered: list[_Field] = []
    position = 0
    for field in fields:
        if field.name == "":
            field = dataclasses.replace(field, field_name=f"{position}{field.field_name}", argument=position)  # noqa: PLW2901 - the field, numbered
            position += 1
        numbered.append(field)
    return tuple(numbered)


def _validate_field(template: str, spec: str, conversion: str | None) -> None:
    if conversion not in {None, "r", "s"}:
        msg = f"{template!r} converts a field with !{conversion}: a key takes !r or !s"
        raise InvalidOptionsError(msg)
    if "{" in spec:
        msg = f"{template!r} puts a field into the spec {spec!r}: a key takes a plain spec"
        raise InvalidOptionsError(msg)
    if spec not in _Digest and spec.isidentifier() and len(spec) > 1:
        digests = ", ".join(_Digest)
        msg = f"{template!r} uses {spec!r}: the digests are {digests}"
        raise InvalidOptionsError(msg)


def _value_text(
    name: str,
    *,
    conversion: str | None,
    spec: str,
    key_secret: bytes,
) -> Callable[[object], str]:
    """The function that writes a value of a field: {x!r} as a key of arguments does, a digest, or by the spec."""
    if conversion is not None:
        convert = str if conversion == "s" else functools.partial(_stable_repr, name)
        return lambda value: format(convert(value), spec)

    match spec:
        case _Digest.BLAKE2B:
            return lambda value: hashlib.blake2b(canonical(value), digest_size=_DIGEST_BYTES).hexdigest()
        case _Digest.SHA256:
            return lambda value: hashlib.sha256(canonical(value)).digest()[:_DIGEST_BYTES].hex()
        case _Digest.HMAC:
            return lambda value: hmac.digest(key_secret, canonical(value), _Digest.SHA256)[:_DIGEST_BYTES].hex()
        case _:
            return lambda value: format(_stable(value), spec)


def _stable(value: object) -> object:
    """Value itself, as its text is the same in every process."""
    if not _has_stable_text(value):
        msg = (
            f"a value of {type(value).__name__} has no stable text for a key: name a plain part of it,"
            " such as {user.id}, or hash it, such as {user:blake2b}"
        )
        raise TypeError(msg)
    return value


def _stable_repr(name: str, value: object) -> str:
    """The text of {name!r}: the repr of a value with a stable text, an enum by its name."""
    if not _has_stable_text(value):
        argument = name or "item"
        msg = (
            f"argument {argument!r} is a {type(value).__name__}: pass key= with a template to name it,"
            f' or to hash it, such as "{{{name}:blake2b}}"'
        )
        raise TypeError(msg)
    if isinstance(value, enum.Enum):
        # apart from its value, which another argument may be
        return f"{type(value).__qualname__}.{value.name}"
    return repr(value)


def _has_stable_text(value: object) -> bool:
    plain = value.value if isinstance(value, enum.Enum) else value
    return isinstance(plain, _STABLE_TYPES)


def _plain(value: object) -> object:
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
            return sorted(value, key=canonical)  # pyright: ignore[reportUnknownArgumentType, reportUnknownVariableType] - members of any type
        case _:
            msg = f"{type(value).__name__} has no canonical form: give the template a plain part of it"
            raise TypeError(msg)


# one encoder for every key: json.dumps with options builds a new one on each call
_CANONICAL: Final = json.JSONEncoder(
    sort_keys=True, separators=_COMPACT, ensure_ascii=False, allow_nan=False, default=_plain
)

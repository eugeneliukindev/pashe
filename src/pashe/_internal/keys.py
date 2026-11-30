from __future__ import annotations

import dataclasses
import datetime as dt
import decimal
import enum
import hashlib
import hmac
import inspect
import json
import string
import uuid
from typing import TYPE_CHECKING, Final, NamedTuple, final, override

from pashe._internal.checks import parse_secret, validate_item_types, validate_type
from pashe.errors import InvalidOptionsError

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from pashe.options import Tags

_PARSER: Final = string.Formatter()
_DIGEST_BYTES: Final = 16  # 128 bits: no two values of a cache collide in practice
_COMPACT: Final = (",", ":")

# The text of these is the same in every process: no address of an object, no order of a set.
_STABLE_TYPES: Final = (str, int, float, bool, type(None), dt.date, dt.time, uuid.UUID, decimal.Decimal)
_BOUND_NAMES: Final = frozenset(("self", "cls"))
_LOCALS: Final = "<locals>"
_LAMBDA: Final = "<lambda>"


@final
class KeyFormat:
    # How the templates of one cache, its locks or its limiter make keys. The secret of hmac lives
    # here alone; b"" is no secret, as parse_secret takes none shorter than 16 bytes.
    __slots__ = ("_key_secret", "_owner")

    def __init__(self, key_secret: str | bytes | None, *, owner: str) -> None:
        """``owner``: the public class the secret was given to, which the errors name."""
        self._key_secret = b"" if key_secret is None else parse_secret("key_secret", key_secret)
        self._owner = owner

    def parse_key(self, key: str | None) -> Template | None:
        """The key= of a decorator: a template, or None for the name of the function and its arguments."""
        validate_type("key", key, str | None)
        return None if key is None else self.parse_template(key)

    def parse_tags(self, tags: Tags) -> tuple[Template, ...]:
        """The tags= of a decorator: not a str, which would split into one tag per letter."""
        return tuple(self.parse_template(tag) for tag in parse_entry_tags(tags))

    def call_keys(
        self,
        function: Callable[..., object],
        key_template: Template | None,
        tag_templates: tuple[Template, ...],
    ) -> CallKeys:
        """The key and the tags of a call of function; with no key_template, its name and every argument but self.

        Every entry carries the tag of its function and the tag of every entry too, so
        invalidate_all needs no scan. A lambda has no name of its own, and a template that names
        no parameter of function is refused here, as it is decorated.
        """
        return self._call_keys(function, key_template, tag_templates, own_tags=(function_tag(function), OwnTag.ALL))

    def item_keys(
        self,
        function: Callable[..., object],
        key_template: Template | None,
        tag_templates: tuple[Template, ...],
    ) -> CallKeys:
        """The key and the tags of an item of a batch function, which a template names {}; by default its repr."""
        if key_template is None:
            key_template = self.parse_template(f"{key_name(function)}:{{!r}}")
        return CallKeys(key_template, tag_templates, arguments=None, own_tags=(function_tag(function), OwnTag.ALL))

    def value_keys(self, name: str, tags: Tags) -> CallKeys:
        """The key and the tags of one of the values named name; the key you give is the one field of both, {key}."""
        # a colon would make "a:b" and its key "c" the key of "a" and its "b:c"
        if not name or ":" in name or name.startswith(OWN):
            msg = f"name {name!r} starts the key of each value: not empty, with no ':', and not starting with {OWN!r}"
            raise InvalidOptionsError(msg)
        tag_templates = self.parse_tags(tags)
        for checked in tag_templates:
            unknown = sorted(checked.names - {"key"})
            if unknown:
                msg = f"{checked} names {{{unknown[0]}}}: a tag of values is made from {{key}} alone"
                raise InvalidOptionsError(msg)
        own_tags = (OwnTag.FUNCTION + name, OwnTag.ALL)
        # a brace of the name is no field
        escaped = name.replace("{", "{{").replace("}", "}}")
        return CallKeys(self.parse_template(f"{escaped}:{{key}}"), tag_templates, arguments=None, own_tags=own_tags)

    def tag_keys(self, function: Callable[..., object], tag_templates: tuple[Template, ...]) -> CallKeys:
        """The tags of a call of function, for invalidates; its key, which nothing reads, is the name of function."""
        return self._call_keys(function, self.parse_template(qualified_name(function)), tag_templates, own_tags=())

    def shared_keys(self, function: Callable[..., object], key_template: Template | None) -> CallKeys:
        """The keys of a lock or a limit of function: one for every call, its name, unless key_template names more."""
        return self._call_keys(function, key_template or self.parse_template(key_name(function)), (), own_tags=())

    def parse_template(self, text: str) -> Template:
        return Template(text, self)

    def field_text(self, value: object, field: _Field) -> str:
        """The text of the value of a field: {x!r} as a key of arguments writes it, a digest, or by the spec."""
        match field.conversion:
            case "r":
                return format(self._repr(value, field.name), field.spec)
            case "s":
                return format(str(value), field.spec)
            case _:
                pass

        if field.digest is not None:
            return self._digest(canonical(value), field.digest)
        if not _has_stable_text(value):
            msg = (
                f"a value of {type(value).__name__} has no stable text for a key: name a plain part of it,"
                " such as {user.id}, or hash it, such as {user:blake2b}"
            )
            raise TypeError(msg)
        return format(value, field.spec)

    def check_spec(self, template: str, spec: str) -> None:
        if spec == _Digest.HMAC and not self._key_secret:
            msg = f"{template!r} uses hmac: give {self._owner} a key_secret"
            raise InvalidOptionsError(msg)
        if "{" in spec:
            msg = f"{template!r} puts a field into the spec {spec!r}: a key takes a plain spec"
            raise InvalidOptionsError(msg)
        if spec not in _Digest and spec.isidentifier() and len(spec) > 1:
            digests = ", ".join(_Digest)
            msg = f"{template!r} uses {spec!r}: the digests are {digests}"
            raise InvalidOptionsError(msg)

    def _call_keys(
        self,
        function: Callable[..., object],
        key_template: Template | None,
        tag_templates: tuple[Template, ...],
        *,
        own_tags: tuple[str, ...],
    ) -> CallKeys:
        name = key_name(function) if key_template is None else qualified_name(function)
        signature = inspect.signature(function)

        # No key=: a template of every argument, as name=repr, but the self or cls of a method, so
        # every instance shares the results. The names tell which part is which, in the backend too.
        if key_template is None:
            bound = _bound_parameter(function, signature)
            fields = "".join(
                f":{parameter}={{{parameter}!r}}" for parameter in signature.parameters if parameter != bound
            )
            key_template = self.parse_template(name + fields)

        for checked in (*tag_templates, key_template):
            unknown = sorted(checked.names - signature.parameters.keys())
            if unknown:
                msg = f"{checked} names {{{unknown[0]}}}: {name} has no such parameter"
                raise InvalidOptionsError(msg)
        return CallKeys(key_template, tag_templates, arguments=_Arguments(signature), own_tags=own_tags)

    def _digest(self, data: bytes, digest: _Digest) -> str:
        match digest:
            case _Digest.BLAKE2B:
                return hashlib.blake2b(data, digest_size=_DIGEST_BYTES).hexdigest()
            case _Digest.SHA256:
                return hashlib.sha256(data).digest()[:_DIGEST_BYTES].hex()
            case _Digest.HMAC:
                return hmac.digest(self._key_secret, data, _Digest.SHA256)[:_DIGEST_BYTES].hex()

    def _repr(self, value: object, name: str) -> str:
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


@final
class Template:
    # A str.format template of a key or a tag. It is read into its fields once, when it is made,
    # and checked there; rendering then fills each field, as str.format would, in plain Python.
    __slots__ = ("_fields", "_key_format", "_tail", "_text", "names")

    def __init__(self, text: str, key_format: KeyFormat) -> None:
        """Made by a KeyFormat, which knows the digests and the secret of hmac."""
        self._text = text
        self._key_format = key_format

        # Read each {field} with the text before it; the text after the last one is the tail.
        fields: list[_Field] = []
        before = ""
        for literal, field_name, spec, conversion in _PARSER.parse(text):
            if field_name is None:
                before += literal
                continue
            if conversion not in {None, "r", "s"}:
                msg = f"{text!r} converts a field with !{conversion}: a key takes !r or !s"
                raise InvalidOptionsError(msg)
            if spec:
                key_format.check_spec(text, spec)
            fields.append(_Field.of(before + literal, field_name, conversion=conversion, spec=spec or ""))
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
            text.append(self._key_format.field_text(value, field))
        text.append(self._tail)
        return "".join(text)

    @override
    def __str__(self) -> str:
        return repr(self._text)


@final
class CallKeys:
    # The key and the tags of a call of a function, or of an item of a batch. A call has its
    # arguments bound to the parameters, which its templates name; an item fills {} and {0}.
    # The own tags of an entry follow those of the templates.
    __slots__ = ("_arguments", "_key_template", "_own_tags", "_tag_templates")

    def __init__(
        self,
        key_template: Template,
        tag_templates: Sequence[Template],
        *,
        arguments: _Arguments | None,
        own_tags: tuple[str, ...],
    ) -> None:
        """``arguments``: of the function of a call; None for an item of a batch."""
        self._key_template = key_template
        self._tag_templates = tuple(tag_templates)
        self._arguments = arguments
        self._own_tags = own_tags

    def key(self, args: Sequence[object], kwargs: Mapping[str, object]) -> str:
        return self._key_template.render(*self._bound_arguments(args, kwargs))

    def tags(self, args: Sequence[object], kwargs: Mapping[str, object]) -> tuple[str, ...]:
        fields = self._bound_arguments(args, kwargs)
        return (*(tag.render(*fields) for tag in self._tag_templates), *self._own_tags)

    def key_and_tags(self, args: Sequence[object], kwargs: Mapping[str, object]) -> KeyAndTags:
        fields = self._bound_arguments(args, kwargs)
        tags = (*(tag.render(*fields) for tag in self._tag_templates), *self._own_tags)
        return KeyAndTags(self._key_template.render(*fields), tags)

    def _bound_arguments(
        self,
        args: Sequence[object],
        kwargs: Mapping[str, object],
    ) -> tuple[Sequence[object], Mapping[str, object]]:
        if self._arguments is None:
            return args, kwargs
        return (), self._arguments.bind(args, kwargs)


@final
class KeyAndTags(NamedTuple):
    key: str
    tags: tuple[str, ...]


@final
@enum.unique
class KeyPrefix(enum.StrEnum):
    # What the cache puts before a key of its own, under the prefix of the cache. The values are
    # the format of keys already in backends: renaming a member is fine, changing a value is not.
    TAG = "__tag:"
    STAMPEDE_LOCK = "__stampede:"
    REVALIDATION_LOCK = "__revalidation:"
    LOCK = "__lock:"
    SLIDING_WINDOW = "__rate:sliding:"
    FIXED_WINDOW = "__rate:fixed:"


@final
@enum.unique
class OwnTag(enum.StrEnum):
    # The tags pashe gives every entry besides those of tags=, so invalidate_all is one more
    # generation and no scan. The values are the format of keys already in backends, as in KeyPrefix.
    ALL = "__all"
    FUNCTION = "__function:"


OWN: Final = "__"  # what every KeyPrefix and OwnTag starts with, and no key or tag of yours may


def parse_entry_key(key: str) -> str:
    """A key of yours, as you give it: a str, not one of the keys of the cache's own."""
    validate_type("key", key, str)
    if key.startswith(OWN):
        msg = f"key {key!r} starts with {OWN!r}, which the keys of the cache's own start with"
        raise InvalidOptionsError(msg)
    return key


def parse_entry_tags(tags: Tags) -> tuple[str, ...]:
    """Tags of yours, or their templates: a list or a tuple of str, none like a tag of pashe's own."""
    validate_type("tags", tags, list | tuple)
    validate_item_types("tags", tags, str)
    own = next((tag for tag in tags if tag.startswith(OWN)), None)
    if own is not None:
        msg = f"tag {own!r} starts with {OWN!r}, which the tags of pashe itself start with"
        raise InvalidOptionsError(msg)
    return tuple(tags)


def function_tag(function: Callable[..., object]) -> str:
    """The tag every entry of function carries, for its invalidate_all."""
    return OwnTag.FUNCTION + qualified_name(function)


def key_name(function: Callable[..., object]) -> str:
    """The qualified name a key starts with when no template names it: a lambda has none of its own."""
    name = qualified_name(function)
    if name.endswith(_LAMBDA):
        msg = f"{name} is a lambda, and every lambda of its module would share its keys: pass key="
        raise InvalidOptionsError(msg)
    return name


def qualified_name(function: Callable[..., object]) -> str:
    name = getattr(function, "__qualname__", None)
    if name is None:
        msg = f"{function!r} has no name for its keys: decorate a def that calls it"
        raise TypeError(msg)
    return f"{function.__module__}.{name}"


def canonical(value: object) -> bytes:
    try:
        text = _CANONICAL.encode(value)
    except (TypeError, ValueError) as error:
        msg = f"cannot hash a {type(value).__name__} into a key: {error}"
        raise TypeError(msg) from error
    return text.encode()


@final
class _Field(NamedTuple):
    # one {field} of a template, as Template read it
    literal: str
    field_name: str
    name: str
    argument: str | int
    has_path: bool
    conversion: str | None
    spec: str
    digest: _Digest | None

    @classmethod
    def of(cls, literal: str, field_name: str, /, *, conversion: str | None, spec: str) -> _Field:
        name = field_name.partition(".")[0].partition("[")[0]
        argument = int(name) if name.isdigit() else name
        digest = _Digest(spec) if spec in _Digest else None
        return cls(literal, field_name, name, argument, name != field_name, conversion, spec, digest)


def _numbered(text: str, fields: list[_Field]) -> tuple[_Field, ...]:
    """The fields with each bare {} at its position, as str.format numbers them; {} and {0} together are refused."""
    if any(field.name == "" for field in fields) and any(isinstance(field.argument, int) for field in fields):
        msg = f"{text!r} mixes {{}} and {{0}}: str.format refuses manual and automatic field numbering"
        raise InvalidOptionsError(msg)

    numbered: list[_Field] = []
    position = 0
    for field in fields:
        if field.name == "":
            field = field._replace(field_name=f"{position}{field.field_name}", argument=position)  # noqa: PLW2901 - the field, numbered
            position += 1
        numbered.append(field)
    return tuple(numbered)


@final
class _Arguments:
    # binds the arguments of a call to the parameters of its function, defaults filled in
    __slots__ = ("_positional", "_signature")

    def __init__(self, signature: inspect.Signature) -> None:
        self._signature = signature
        kinds = [parameter.kind for parameter in signature.parameters.values()]
        plain = all(kind is inspect.Parameter.POSITIONAL_OR_KEYWORD for kind in kinds)
        self._positional = tuple(signature.parameters) if plain else None

    def bind(self, args: Sequence[object], kwargs: Mapping[str, object]) -> dict[str, object]:
        if self._positional is not None and not kwargs and len(args) == len(self._positional):
            # what bind makes of it, at a fraction of its cost
            return dict(zip(self._positional, args, strict=True))
        bound = self._signature.bind(*args, **kwargs)
        bound.apply_defaults()
        return bound.arguments


def _bound_parameter(function: Callable[..., object], signature: inspect.Signature) -> str | None:
    """The self or cls of a method, which its keys leave out; None for a function."""
    owner = function.__qualname__.rpartition(".")[0]
    first = next(iter(signature.parameters), None)
    in_class = bool(owner) and not owner.endswith(_LOCALS)
    return first if in_class and first in _BOUND_NAMES else None


@final
@enum.unique
class _Digest(enum.StrEnum):
    BLAKE2B = "blake2b"
    SHA256 = "sha256"
    HMAC = "hmac"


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

"""The keys of functions: the templates of a decorator, filled with the arguments of a call."""

from __future__ import annotations

import inspect
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, final

from pashe._internal.checks import parse_secret, validate_type
from pashe._internal.keys.template import Template
from pashe._internal.layout import OWN, OwnTag, parse_entry_tags
from pashe.errors import InvalidOptionsError

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from pashe.options import Tags

    # what fills a template: {} and {0}, then the fields by name
    type Fields = tuple[Sequence[object], Mapping[str, object]]

_BOUND_NAMES: Final = frozenset(("self", "cls"))
_LOCALS: Final = "<locals>"
_LAMBDA: Final = "<lambda>"


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class EntryKey:
    key: str
    tags: tuple[str, ...]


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

    def entry_keys(
        self,
        function: Callable[..., object],
        key_template: Template | None,
        tag_templates: tuple[Template, ...],
    ) -> KeyTemplates:
        """The key and the tags of a call of function; with no key_template, its name and every argument but self.

        Every entry carries the tag of its function and the tag of every entry too, so
        invalidate_all needs no scan. A lambda has no name of its own, and a template that names
        no parameter of function is refused here, as it is decorated.
        """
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

        arguments = _Arguments(signature, name, (*tag_templates, key_template))
        own_tags = (function_tag(function), OwnTag.ALL)
        return KeyTemplates(key_template, tag_templates, fields=arguments.fields, own_tags=own_tags)

    def item_keys(
        self,
        function: Callable[..., object],
        key_template: Template | None,
        tag_templates: tuple[Template, ...],
    ) -> KeyTemplates:
        """The key and the tags of an item of a batch function, which a template names {}; by default its repr."""
        if key_template is None:
            key_template = self.parse_template(f"{key_name(function)}:{{!r}}")
        own_tags = (function_tag(function), OwnTag.ALL)
        return KeyTemplates(key_template, tag_templates, fields=_as_given, own_tags=own_tags)

    def value_keys(self, name: str, tags: Tags) -> KeyTemplates:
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
        return KeyTemplates(
            self.parse_template(f"{escaped}:{{key}}"), tag_templates, fields=_as_given, own_tags=own_tags
        )

    def call_tags(self, function: Callable[..., object], tag_templates: tuple[Template, ...]) -> CallTags:
        arguments = _Arguments(inspect.signature(function), qualified_name(function), tag_templates)
        return CallTags(tag_templates, arguments)

    def lock_key(self, function: Callable[..., object], key_template: Template | None) -> LockKey:
        """The key of a lock or a limit of function: one for every call, its name, unless key_template names more."""
        template = key_template or self.parse_template(key_name(function))
        return LockKey(template, _Arguments(inspect.signature(function), qualified_name(function), (template,)))

    def parse_template(self, text: str) -> Template:
        return Template(text, key_secret=self._key_secret, owner=self._owner)


@final
class KeyTemplates:
    # The key and the tags of an entry, from the arguments of a call, an item of a batch or a key of values.
    # The own tags of an entry follow those of the templates.
    __slots__ = ("_fields", "_key_template", "_own_tags", "_tag_templates")

    def __init__(
        self,
        key_template: Template,
        tag_templates: tuple[Template, ...],
        *,
        fields: Callable[[Sequence[object], Mapping[str, object]], Fields],
        own_tags: tuple[str, ...],
    ) -> None:
        self._key_template = key_template
        self._tag_templates = tag_templates
        self._fields = fields
        self._own_tags = own_tags

    def key(self, args: Sequence[object], kwargs: Mapping[str, object]) -> str:
        return self._key_template.render(*self._fields(args, kwargs))

    def entry_key(self, args: Sequence[object], kwargs: Mapping[str, object]) -> EntryKey:
        fields = self._fields(args, kwargs)
        tags = (*(tag.render(*fields) for tag in self._tag_templates), *self._own_tags)
        return EntryKey(key=self._key_template.render(*fields), tags=tags)


@final
class CallTags:
    # the tags a call of a function names
    __slots__ = ("_arguments", "_tag_templates")

    def __init__(self, tag_templates: tuple[Template, ...], arguments: _Arguments) -> None:
        self._tag_templates = tag_templates
        self._arguments = arguments

    def tags(self, args: Sequence[object], kwargs: Mapping[str, object]) -> tuple[str, ...]:
        fields = self._arguments.fields(args, kwargs)
        return tuple(tag.render(*fields) for tag in self._tag_templates)


@final
class LockKey:
    # the key of a lock or a limit that a call of a function takes
    __slots__ = ("_arguments", "_key_template")

    def __init__(self, key_template: Template, arguments: _Arguments) -> None:
        self._key_template = key_template
        self._arguments = arguments

    def key(self, args: Sequence[object], kwargs: Mapping[str, object]) -> str:
        return self._key_template.render(*self._arguments.fields(args, kwargs))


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


@final
class _Arguments:
    # binds the arguments of a call to the parameters of its function, defaults filled in
    __slots__ = ("_positional", "_signature")

    def __init__(
        self,
        signature: inspect.Signature,
        name: str,
        templates: tuple[Template, ...],
    ) -> None:
        """InvalidOptionsError when one of templates, which a call fills, names no parameter of the function name."""
        for checked in templates:
            unknown = sorted(checked.names - signature.parameters.keys())
            if unknown:
                msg = f"{checked} names {{{unknown[0]}}}: {name} has no such parameter"
                raise InvalidOptionsError(msg)

        self._signature = signature
        kinds = [parameter.kind for parameter in signature.parameters.values()]
        plain = all(kind is inspect.Parameter.POSITIONAL_OR_KEYWORD for kind in kinds)
        self._positional = tuple(signature.parameters) if plain else None

    def fields(self, args: Sequence[object], kwargs: Mapping[str, object]) -> Fields:
        if self._positional is not None and not kwargs and len(args) == len(self._positional):
            # what bind makes of it, at a fraction of its cost
            return (), dict(zip(self._positional, args, strict=True))
        bound = self._signature.bind(*args, **kwargs)
        bound.apply_defaults()
        return (), bound.arguments


def _bound_parameter(function: Callable[..., object], signature: inspect.Signature) -> str | None:
    """The self or cls of a method, which its keys leave out; None for a function."""
    owner = function.__qualname__.rpartition(".")[0]
    first = next(iter(signature.parameters), None)
    in_class = bool(owner) and not owner.endswith(_LOCALS)
    return first if in_class and first in _BOUND_NAMES else None


def _as_given(args: Sequence[object], kwargs: Mapping[str, object]) -> Fields:
    """An item of a batch fills {}, and a key of values {key}: there is no function to bind them to."""
    return args, kwargs

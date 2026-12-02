from __future__ import annotations

import enum
import functools
import hashlib
import inspect
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, ClassVar, Final, NewType, TypeAliasType, get_args, get_origin, get_type_hints

from pashe.errors import InvalidOptionsError

if TYPE_CHECKING:
    from collections.abc import Callable

_FINGERPRINT_BYTES: Final = 8
_MAPPING_ARGUMENTS: Final = 2


def return_type(function: Callable[..., object]) -> object:
    """Read once, when the function is decorated: every name its annotations use must be defined by then."""
    try:
        hints = get_type_hints(function)
    except NameError as error:
        name = _name(function)
        msg = (
            f"{name} is annotated with {error.name}, which is not defined yet: define or import it above {name};"
            " a method that returns its own class takes the decorator after the class, as Node.load = cache(...)(Node.load)"
        )
        raise InvalidOptionsError(msg) from error
    return hints.get("return", Any)


def item_result_type(function: Callable[..., object]) -> object:
    """A batch stores each result of the dict it returns on its own, so the codec rebuilds R of dict[K, R]."""
    form = return_type(function)
    if form is Any:
        return Any

    origin = get_origin(form) or form
    if not (isinstance(origin, type) and issubclass(origin, Mapping)):
        msg = f"{_name(function)} must return dict[K, R], not {_name(form)}"
        raise InvalidOptionsError(msg)

    arguments = get_args(form)
    return arguments[1] if len(arguments) == _MAPPING_ARGUMENTS else Any


@functools.cache
def fingerprint(form: object) -> bytes:
    return hashlib.blake2b(_describe(form, frozenset()).encode(), digest_size=_FINGERPRINT_BYTES).hexdigest().encode()


def _name(form: object) -> str:
    """A function or a class by its name; a generic, such as list[int], as it is written."""
    return getattr(form, "__qualname__", repr(form)) if get_origin(form) is None else repr(form)


def _describe(form: object, seen: frozenset[object]) -> str:  # noqa: PLR0911, WPS212 - one return for each kind of type
    """What a type alias or a NewType stands for counts: a value of the alias changed is another shape."""
    if isinstance(form, TypeAliasType):
        return form.__name__ if form in seen else _describe(form.__value__, seen | {form})
    if isinstance(form, NewType):
        return f"{form.__name__}<{_describe(form.__supertype__, seen)}>"
    origin = get_origin(form)
    if origin is not None:
        arguments = ",".join(_describe(argument, seen) for argument in get_args(form))
        return f"{_describe(origin, seen)}[{arguments}]"
    if not inspect.isclass(form):
        return repr(form)

    name = f"{form.__module__}.{form.__qualname__}"
    if form in seen:
        return name
    if issubclass(form, enum.Enum):
        return name + repr([member.value for member in form])

    hints = _data_fields(form)
    if hints is None:
        # a name its annotations use cannot be resolved: the class is known by its name alone
        return name

    inner = seen | {form}
    fields = ",".join(f"{field}:{_describe(hint, inner)}" for field, hint in hints.items())
    return f"{name}{{{fields}}}" if fields else name


def _data_fields(cls: type) -> dict[str, object] | None:
    """The annotated fields that hold data, by name; None when an annotation names what is not defined.

    A field of the class itself, such as __pydantic_extra__ or a ClassVar, holds none.
    """
    try:
        hints = get_type_hints(cls)
    except (NameError, TypeError):
        return None
    return {
        name: hint for name, hint in hints.items() if not name.startswith("__") and get_origin(hint) is not ClassVar
    }

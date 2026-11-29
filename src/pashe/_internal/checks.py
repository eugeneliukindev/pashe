from __future__ import annotations

import inspect
import types
from collections.abc import Callable
from datetime import timedelta
from typing import (
    TYPE_CHECKING,
    Any,
    Final,
    get_args,
)

from pashe.errors import InvalidOptionsError

if TYPE_CHECKING:
    from collections.abc import Iterable

    from pashe.options import Duration

# What a user gives is checked here, once, where it comes in. validate_* checks and returns None;
# parse_* checks and returns the value in the form the code inside trusts, such as seconds. A check
# that the lines after it rely on uses isinstance itself, which the type checkers see, and type_error.
__all__ = [
    "DURATION",
    "FUNCTION",
    "duration_seconds",
    "is_async",
    "parse_int",
    "parse_positive_seconds",
    "parse_seconds",
    "parse_secret",
    "parse_timeout",
    "parse_ttl",
    "type_error",
    "validate_error_classes",
    "validate_item_types",
    "validate_positive",
    "validate_type",
]

DURATION: Final = int | float | timedelta  # what isinstance checks a Duration as
_NUMBER: Final = int | float

# isinstance takes Callable for any function, while the type checkers see a special form, not a type.
FUNCTION: Final[type] = Callable  # type: ignore[assignment]

_MIN_SECRET: Final = 16  # bytes of a secret, as every HMAC-SHA256 of pashe takes it


def validate_type(
    name: str,
    value: object,
    kind: type | types.UnionType,
) -> None:
    """``kind`` is a class or a union of classes as isinstance takes it, such as str | None."""
    if not isinstance(value, kind):
        raise type_error(name, value, kind)


def type_error(
    name: str,
    value: object,
    kind: type | types.UnionType,
) -> TypeError:
    """The error of a value that is not of kind, for the caller to raise."""
    names = " or ".join(_name(member) for member in get_args(kind) or (kind,))
    return TypeError(f"{name} must be {names}, not {type(value).__name__}")


def validate_item_types(
    name: str,
    values: Iterable[object],
    kind: type | types.UnionType,
) -> None:
    for index, value in enumerate(values):
        validate_type(f"{name}[{index}]", value, kind)


def validate_error_classes(name: str, values: object) -> None:
    if not isinstance(values, tuple):
        raise type_error(name, values, tuple)
    errors: tuple[object, ...] = values  # pyright: ignore[reportUnknownVariableType] - isinstance leaves the items unknown
    for index, value in enumerate(errors):
        if not (isinstance(value, type) and issubclass(value, Exception)):
            msg = f"{name}[{index}] must be a class of exceptions, such as ValueError, not {value!r}"
            raise TypeError(msg)


def validate_positive(
    name: str,
    value: object,
    meaning: str,
) -> None:
    """A number more than 0; an int with a bound is parse_int."""
    if not isinstance(value, int | float):
        raise type_error(name, value, _NUMBER)
    if not value > 0:
        msg = f"{name} is {value}: {meaning}"
        raise InvalidOptionsError(msg)


def parse_secret(name: str, secret: object) -> bytes:
    """A key of HMAC-SHA256, as bytes: shorter than 16 it is too easy to guess."""
    if not isinstance(secret, str | bytes):
        raise type_error(name, secret, str | bytes)
    key = secret.encode() if isinstance(secret, str) else secret
    if len(key) < _MIN_SECRET:
        msg = f"{name} needs at least {_MIN_SECRET} bytes"
        raise InvalidOptionsError(msg)
    return key


def parse_seconds(
    name: str,
    value: object,
    meaning: str,
) -> float:
    """A duration as seconds, 0 or more; meaning says what it is for."""
    seconds = _seconds(value)
    if seconds is None:
        raise type_error(name, value, DURATION)
    if seconds < 0:
        msg = f"{name} is {value!r}: {meaning}, 0 or more seconds"
        raise InvalidOptionsError(msg)
    return seconds


def parse_positive_seconds(
    name: str,
    value: object,
    meaning: str,
) -> float:
    """A duration as seconds, more than 0; meaning says what it is for."""
    seconds = _seconds(value)
    if seconds is None:
        raise type_error(name, value, DURATION)
    if seconds <= 0:
        msg = f"{name} is {value!r}: {meaning}, more than 0 seconds"
        raise InvalidOptionsError(msg)
    return seconds


def parse_timeout(
    name: str,
    value: object,
    meaning: str,
) -> float | None:
    """The most to wait; None waits as long as it takes."""
    return None if value is None else parse_seconds(name, value, meaning)


def parse_ttl(
    name: str,
    value: object,
    meaning: str,
) -> float | Callable[[Any], Duration]:
    """How long a result is fresh: a duration, or a function of the result that returns one."""
    if callable(value):
        return value  # pyright: ignore[reportReturnType]  # its result is checked when it returns one
    try:
        return parse_seconds(name, value, meaning)
    except TypeError:  # a ttl may be a function too, which the error names
        raise type_error(name, value, DURATION | FUNCTION) from None


def parse_int(
    name: str,
    value: object,
    *,
    low: int,
    high: int | None = None,
    meaning: str,
) -> int:
    """An int from low to high; with no high, any from low up."""
    if not isinstance(value, int):
        raise type_error(name, value, int)
    if value < low or (high is not None and value > high):
        msg = f"{name} is {value}: {meaning}"
        raise InvalidOptionsError(msg)
    return value


def duration_seconds(duration: Duration, /) -> float:
    """Return a duration as the options take it, seconds or a timedelta, in seconds.

    Args:
        duration: seconds, or a timedelta.

    Returns:
        The seconds.

    Raises:
        TypeError: an argument is not of the type its annotation names.

    Examples:
        >>> from datetime import timedelta
        >>> from pashe.options import duration_seconds
        >>> duration_seconds(timedelta(minutes=1)), duration_seconds(30)
        (60.0, 30.0)
    """
    seconds = _seconds(duration)
    if seconds is None:
        raise type_error("duration", duration, DURATION)  # noqa: EM101 - the name of the argument, not a message
    return seconds


def is_async(function: Callable[..., object]) -> bool:
    return inspect.iscoroutinefunction(function) or inspect.iscoroutinefunction(type(function).__call__)


def _seconds(duration: object) -> float | None:
    """A duration in seconds, None for what is not one."""
    if isinstance(duration, timedelta):
        return duration.total_seconds()
    if isinstance(duration, int | float):
        return float(duration)
    return None


def _name(kind: object) -> str:
    if kind is types.NoneType:
        return "None"
    if kind is FUNCTION:
        return "a function"
    return kind.__name__ if isinstance(kind, type) else repr(kind)

from __future__ import annotations

# validate_* checks and returns None; parse_* checks and returns the value in the form the code inside trusts, such as
# seconds.
__all__ = [
    "DURATION",
    "FUNCTION",
    "duration_seconds",
    "is_async",
    "parse_error_classes",
    "parse_int",
    "parse_old_secrets",
    "parse_positive_seconds",
    "parse_seconds",
    "parse_secret",
    "parse_timeout",
    "parse_ttl",
    "validate_item_types",
    "validate_positive",
    "validate_type",
]

import inspect
import math
import types
from collections.abc import Callable
from datetime import timedelta
from typing import (
    TYPE_CHECKING,
    Any,
    Final,
    TypeGuard,
    get_args,
)

from pashe.errors import InvalidOptionsError

if TYPE_CHECKING:
    from collections.abc import Iterable

    from pashe.options import Duration

# isinstance takes Callable for any function, while the type checkers see a special form, not a type.
FUNCTION: Final[type] = Callable  # type: ignore[assignment]

DURATION: Final = int | float | timedelta

_NUMBER: Final = int | float
_MIN_SECRET: Final = 16  # bytes of a secret, as every HMAC-SHA256 of pashe takes it


def validate_type(
    name: str,
    value: object,
    kind: type | types.UnionType,
) -> None:
    """``kind`` is a class or a union of classes as isinstance takes it, such as str | None.

    A bool is an int to isinstance, and no number here unless kind names bool.
    """
    if not isinstance(value, kind) or (isinstance(value, bool) and bool not in (get_args(kind) or (kind,))):
        raise _type_error(name, value, kind)


def validate_item_types(
    name: str,
    values: Iterable[object],
    kind: type | types.UnionType,
) -> None:
    for index, value in enumerate(values):
        validate_type(f"{name}[{index}]", value, kind)


def parse_error_classes(name: str, value: object) -> tuple[type[Exception], ...]:
    """One class of exceptions, or a tuple of them, as a tuple."""
    given: tuple[object, ...] = value if isinstance(value, tuple) else (value,)  # pyright: ignore[reportUnknownVariableType] - isinstance leaves the items unknown
    errors: list[type[Exception]] = []
    for error in given:
        if not (isinstance(error, type) and issubclass(error, Exception)):
            msg = f"{name} must be a class of exceptions, such as ValueError, or a tuple of them, not {error!r}"
            raise TypeError(msg)
        errors.append(error)

    return tuple(errors)


def validate_positive(
    name: str,
    value: object,
    meaning: str,
) -> None:
    """A finite number more than 0; an int with a bound is parse_int."""
    if not isinstance(value, int | float) or isinstance(value, bool):
        raise _type_error(name, value, _NUMBER)
    if not (value > 0 and math.isfinite(value)):
        msg = f"{name} is {value}: {meaning}"
        raise InvalidOptionsError(msg)


def parse_secret(name: str, secret: object) -> bytes:
    """A key of HMAC-SHA256, as bytes: shorter than 16 it is too easy to guess."""
    if not isinstance(secret, str | bytes):
        raise _type_error(name, secret, str | bytes)

    key = secret.encode() if isinstance(secret, str) else secret
    if len(key) < _MIN_SECRET:
        msg = f"{name} needs at least {_MIN_SECRET} bytes"
        raise InvalidOptionsError(msg)
    return key


def parse_old_secrets(name: str, old_secrets: object) -> list[bytes]:
    if not _is_list_or_tuple(old_secrets):
        raise _type_error(name, old_secrets, list | tuple)  # pyrefly: ignore[implicit-any-type-argument]  # the classes isinstance takes, not a type to parameterize
    return [parse_secret(f"{name}[{index}]", old_secret) for index, old_secret in enumerate(old_secrets)]


def parse_strings(name: str, value: object) -> tuple[str, ...]:
    """A list or a tuple of str, as a tuple: a lone str is refused, as it would split into letters."""
    if not _is_list_or_tuple(value):
        raise _type_error(name, value, list | tuple)  # pyrefly: ignore[implicit-any-type-argument]  # as above
    validate_item_types(name, value, str)
    return tuple(str(item) for item in value)


def parse_seconds(
    name: str,
    value: object,
    meaning: str,
) -> float:
    """A duration as seconds, 0 or more; meaning says what it is for."""
    seconds = _seconds(value)
    if seconds is None:
        raise _type_error(name, value, DURATION)
    if not math.isfinite(seconds) or seconds < 0:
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
        raise _type_error(name, value, DURATION)
    if not math.isfinite(seconds) or seconds <= 0:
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
    except TypeError:
        raise _type_error(name, value, DURATION | FUNCTION) from None


def parse_int(
    name: str,
    value: object,
    *,
    low: int,
    high: int | None = None,
    meaning: str,
) -> int:
    """An int from low to high; with no high, any from low up; a bool is no count."""
    if not isinstance(value, int) or isinstance(value, bool):
        raise _type_error(name, value, int)
    if value < low or (high is not None and value > high):
        msg = f"{name} is {value}: {meaning}"
        raise InvalidOptionsError(msg)
    return value


def duration_seconds(duration: Duration, /) -> float:
    """A duration as the options take it, seconds or a timedelta, in seconds; TypeError for anything else.

    NaN or an infinity is InvalidOptionsError.
    """
    seconds = _seconds(duration)
    if seconds is None:
        raise _type_error("duration", duration, DURATION)  # noqa: EM101 - the name of the argument, not a message
    if not math.isfinite(seconds):
        msg = f"a duration is {seconds}: a finite number of seconds"
        raise InvalidOptionsError(msg)
    return seconds


def is_async(function: Callable[..., object]) -> bool:
    return inspect.iscoroutinefunction(function) or inspect.iscoroutinefunction(type(function).__call__)


def _is_list_or_tuple(value: object) -> TypeGuard[list[object] | tuple[object, ...]]:
    return isinstance(value, list | tuple)  # pyrefly: ignore[implicit-any-type-argument]  # as above


def _type_error(
    name: str,
    value: object,
    kind: type | types.UnionType,
) -> TypeError:
    """The error of a value that is not of kind, for the caller to raise."""
    names = " or ".join(_name(member) for member in get_args(kind) or (kind,))
    return TypeError(f"{name} must be {names}, not {type(value).__name__}")


def _name(kind: object) -> str:
    if kind is types.NoneType:
        return "None"
    if kind is FUNCTION:
        return "a function"
    return kind.__name__ if isinstance(kind, type) else repr(kind)


def _seconds(duration: object) -> float | None:
    """A duration in seconds, None for what is not one, such as a bool."""
    if isinstance(duration, timedelta):
        return duration.total_seconds()
    if isinstance(duration, int | float) and not isinstance(duration, bool):
        return float(duration)
    return None

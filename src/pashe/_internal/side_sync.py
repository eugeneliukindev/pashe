from __future__ import annotations

from typing import TYPE_CHECKING, Literal, Protocol

from pashe._internal.checks import is_async
from pashe.errors import InvalidOptionsError

if TYPE_CHECKING:
    from collections.abc import Callable


class Decorator(Protocol):
    """A decorator of a ``def`` function that keeps its signature, as locked, limited and invalidates return."""

    def __call__[**P, R](self, function: Callable[P, R], /) -> Callable[P, R]:
        """Return function, run as the decorator says."""
        ...


def validate_sync(
    function: Callable[..., object],
    action: Literal["decorate", "cache", "give"],
    owner: object,
) -> None:
    """``owner``: the object that takes function, such as a cache whose decorator does; the error names its async twin."""
    if is_async(function):
        twin = f"Async{type(owner).__name__}"
        to = "to" if action == "give" else "with"
        msg = f"{getattr(function, '__qualname__', function)} is async: {action} it {to} {twin}"
        raise TypeError(msg)


def shield[T](value: T) -> T:
    return value


def validate_load_timeout(timeout_seconds: float) -> None:
    """A thread cannot be stopped from outside it: a def load runs to its end, so Load.timeout is refused."""
    if timeout_seconds:
        msg = f"Load.timeout is {timeout_seconds:g}: a def load cannot be stopped in its thread; AsyncCache cancels its loads"
        raise InvalidOptionsError(msg)

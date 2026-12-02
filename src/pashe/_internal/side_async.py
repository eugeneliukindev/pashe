from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Final, Literal, Protocol

from pashe._internal.checks import is_async

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

ashield: Final = asyncio.shield


class AsyncDecorator(Protocol):
    """A decorator of an ``async def`` function that keeps its signature, as locked, limited and invalidates return."""

    def __call__[**P, R](self, function: Callable[P, Awaitable[R]], /) -> Callable[P, Awaitable[R]]:
        """Return function, run as the decorator says."""
        ...


def validate_async(
    function: Callable[..., object],
    action: Literal["decorate", "cache", "give"],
    owner: object,
) -> None:
    """``owner``: the object that takes function, such as a cache whose decorator does; the error names its sync twin."""
    if not is_async(function):
        twin = type(owner).__name__.removeprefix("Async")
        to = "to" if action == "give" else "with"
        msg = f"{getattr(function, '__qualname__', function)} is not async: {action} it {to} {twin}"
        raise TypeError(msg)


def avalidate_load_timeout(timeout_seconds: float) -> None:
    """Every Load.timeout works on this side: a task past it is cancelled."""

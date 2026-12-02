from __future__ import annotations

import time
from typing import TYPE_CHECKING, Final, override

from pashe._internal.checks import parse_int, parse_positive_seconds, parse_timeout
from pashe._internal.keys.layout import KeyPrefix

if TYPE_CHECKING:
    from pashe.errors import LockLostError

_EXTENDS_PER_TTL: Final = 3  # a held lock is extended this many times within one ttl


class BaseLock:
    """What both locks share: the key, the ttl, the slots in the backend and what a lost lock raises."""

    __slots__ = ("_key", "_lost", "_slots", "_timeout", "_ttl")

    def __init__(
        self,
        *,
        key: str,
        ttl: float,
        timeout: float | None,
        max_holders: int,
    ) -> None:
        """``ttl`` and timeout in seconds, as parse_lock_ttl and parse_lock_timeout gave them."""
        self._key = key
        self._ttl = ttl
        self._timeout = timeout
        self._slots = lock_slots(key, max_holders)

        self._lost: LockLostError | None = None

    @property
    def key(self) -> str:
        """The key of the lock, without the prefix of its locks."""
        return self._key

    @override
    def __repr__(self) -> str:
        """Show the key and the options of the lock."""
        options = f"ttl={self._ttl}, timeout={self._timeout}, max_holders={len(self._slots)}"
        return f"{type(self).__name__}({self._key!r}, {options})"

    @property
    def _extend_interval(self) -> float:
        return self._ttl / _EXTENDS_PER_TTL

    def _retry_pause(self, held_until: float) -> float | None:
        """After an extension failed: the wait before the next try, half of what is left; None once too little is left.

        ``held_until``: the monotonic time the lock expires at without an extension.
        """
        left = held_until - time.monotonic()
        return left / 2 if left > self._extend_interval / 2 else None


def lock_slots(key: str, max_holders: int) -> tuple[str, ...]:
    """A key in the backend for each holder: no key of a lock of yours is a slot of another."""
    return (KeyPrefix.LOCK + key, *(f"{KeyPrefix.LOCK_SLOT}{slot}:{key}" for slot in range(1, max_holders)))


def parse_lock_max_holders(max_holders: object) -> int:
    return parse_int("max_holders", max_holders, low=1, meaning="how many may hold the lock at once, 1 or more")


def parse_lock_ttl(ttl: object) -> float:
    return parse_positive_seconds("ttl", ttl, "how long a lock lives without an extension")


def parse_lock_timeout(timeout: object) -> float | None:
    return parse_timeout("timeout", timeout, "the most entering a lock waits")

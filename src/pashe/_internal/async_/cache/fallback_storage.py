from __future__ import annotations

from typing import TYPE_CHECKING, final

from pashe._internal.cache.entry import OnError
from pashe.errors import BackendError, ValueTooLargeError
from pashe.hooks import Failure, Operation

if TYPE_CHECKING:
    from collections.abc import Sequence

    from pashe._internal.async_.backends.backend import AsyncBackend
    from pashe._internal.cache.entry import NewEntry
    from pashe.hooks import Hook
    from pashe.options import Fallback


@final
class AsyncFallbackStorage:
    # Where entries live while the backend fails: under no tags, as no invalidation reaches them, and
    # for a short while. A fallback that fails too finds nothing and stores nothing.
    __slots__ = ("_fallback", "_hooks")

    def __init__(self, fallback: Fallback[AsyncBackend], *, hooks: Hook) -> None:
        self._fallback = fallback
        self._hooks = hooks

    async def stand_in(
        self,
        keys: Sequence[str],
        failure: Failure,
        on_error: OnError,  # noqa: ARG002 - of the contract: what has nothing to answer raises on it
    ) -> list[bytes | None]:
        """What it has of keys, for the backend that just failed: the hooks hear of failure."""
        self._hooks.on_error(failure)
        return [await self._get(key) for key in keys]  # noqa: WPS476 - a local backend, nothing to win at once

    async def set_many(self, by_key: Sequence[tuple[str, NewEntry]]) -> list[bool]:
        """Keep each while it is fresh, or for the ttl of the fallback if that is shorter; whether each is kept."""
        return [await self._set(key, new) for key, new in by_key]  # noqa: WPS476 - as above

    async def _get(self, key: str) -> bytes | None:
        try:
            return await self._fallback.backend.get(key)
        except BackendError as error:
            self._hooks.on_error(Failure(Operation.FALLBACK_GET, key, error))
            return None

    async def _set(self, key: str, new: NewEntry) -> bool:
        ttl = min(new.fresh_seconds, self._fallback.ttl) if new.fresh_seconds > 0 else self._fallback.ttl
        try:
            await self._fallback.backend.set(key, new.entry.to_bytes([]), ttl=ttl)
        except (BackendError, ValueTooLargeError) as error:
            self._hooks.on_error(Failure(Operation.FALLBACK_SET, key, error))
            return False
        return True


@final
class AsyncNoOpFallbackStorage:
    # What a cache has unless it is given a fallback: nothing stands for a backend that failed.
    __slots__ = ("_hooks",)

    def __init__(self, *, hooks: Hook) -> None:
        self._hooks = hooks

    async def stand_in(
        self,
        keys: Sequence[str],
        failure: Failure,
        on_error: OnError,
    ) -> list[bytes | None]:
        """Raise the error of failure, unless a load answers: then the hooks hear of it, and it has nothing."""
        if on_error is OnError.RAISE:
            raise failure.error
        self._hooks.on_error(failure)
        return [None for _ in keys]

    async def set_many(self, by_key: Sequence[tuple[str, NewEntry]]) -> list[bool]:
        """Keep none."""
        return [False for _ in by_key]

from __future__ import annotations

from typing import TYPE_CHECKING, final

from pashe._internal.cache.entry import pack
from pashe.errors import BackendError, ValueTooLargeError
from pashe.hooks import Failure, Operation

if TYPE_CHECKING:
    from pashe._internal.async_.backends.backend import AsyncBackend
    from pashe._internal.cache.entry import Encoded
    from pashe.hooks import Hook
    from pashe.options import Fallback


@final
class AsyncFallbackStore:
    # Where entries live while the backend fails: under no tags, as no invalidation reaches them, and
    # for a short while. A fallback that fails too finds nothing and keeps nothing.
    __slots__ = ("_fallback", "_hooks")

    def __init__(self, fallback: Fallback[AsyncBackend], *, hooks: Hook) -> None:
        self._fallback = fallback
        self._hooks = hooks

    async def get(self, key: str) -> bytes | None:
        try:
            return await self._fallback.backend.get(key)
        except BackendError as error:
            self._hooks.on_error(Failure(Operation.FALLBACK_GET, key, error))
            return None

    async def store(self, key: str, encoded: Encoded) -> bool:
        """Keep encoded while it is fresh, or for the ttl of the fallback if that is shorter; whether it is kept."""
        ttl = min(encoded.fresh_seconds, self._fallback.ttl) if encoded.fresh_seconds > 0 else self._fallback.ttl
        try:
            await self._fallback.backend.set(key, pack(encoded.entry, ()), ttl=ttl)
        except (BackendError, ValueTooLargeError) as error:
            self._hooks.on_error(Failure(Operation.FALLBACK_SET, key, error))
            return False
        return True

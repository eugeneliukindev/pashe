from __future__ import annotations

import contextlib
import threading
from typing import TYPE_CHECKING, Final, final

from pashe.errors import ValueTooLargeError

if TYPE_CHECKING:
    from collections.abc import Sequence

    from pashe._internal.async_.backends.memory import AsyncMemoryBackend

_STRIPES: Final = 256


@final
class AsyncCopies:
    # The copies of one process. A value read before its key was dropped is never stored: set takes the
    # version of the key before the read, and a drop changes it.
    __slots__ = ("_all", "_lock", "_memory", "_stripes", "_ttl_seconds")

    def __init__(self, memory: AsyncMemoryBackend, ttl_seconds: float) -> None:
        self._memory = memory
        self._ttl_seconds = ttl_seconds

        self._lock = threading.Lock()
        self._all = 0
        self._stripes = [0] * _STRIPES  # noqa: WPS435 - ints are immutable: no item is shared

    def version(self, key: str) -> int:
        return self._all + self._stripes[hash(key) % _STRIPES]

    async def get_many(self, keys: Sequence[str]) -> list[bytes | None]:
        return await self._memory.get_many(keys)

    async def set(
        self,
        key: str,
        value: bytes,
        *,
        version: int,
    ) -> None:
        """``version``: of key before value was read."""
        if self.version(key) != version:
            return
        with contextlib.suppress(ValueTooLargeError):
            await self._memory.set(key, value, ttl=self._ttl_seconds)
        # a drop of another thread came during the copy and may have missed it
        if self.version(key) != version:
            await self._memory.delete(key)

    async def drop(self, keys: Sequence[str]) -> None:
        with self._lock:
            for key in keys:
                self._stripes[hash(key) % _STRIPES] += 1
        await self._memory.delete_many(keys)

    async def clear(self) -> None:
        with self._lock:
            self._all += 1
        await self._memory.clear()

    async def aclose(self) -> None:
        await self._memory.aclose()

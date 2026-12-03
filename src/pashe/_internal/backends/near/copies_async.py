from __future__ import annotations

import contextlib
import threading
from typing import TYPE_CHECKING, Final, final

from pashe.errors import EntryTooLargeError

if TYPE_CHECKING:
    from collections.abc import Sequence

    from pashe._internal.backends.memory_async import AsyncMemoryBackend

_STRIPES: Final = 256


@final
class AsyncCopies:
    # The copies of one process. A value read before its key was dropped is never stored: set takes the
    # version of the key before the read, and a drop changes it.
    __slots__ = ("_clears", "_drops", "_local", "_local_ttl", "_lock")

    def __init__(self, local: AsyncMemoryBackend, local_ttl: float) -> None:
        self._local = local
        self._local_ttl = local_ttl

        self._lock = threading.Lock()
        self._clears = 0
        self._drops = [0] * _STRIPES  # noqa: WPS435 - ints are immutable: no item is shared

    def version(self, key: str) -> int:
        return self._clears + self._drops[hash(key) % _STRIPES]

    async def get_many(self, keys: Sequence[str]) -> list[bytes | None]:
        return await self._local.get_many(keys)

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

        with contextlib.suppress(EntryTooLargeError):
            await self._local.set(key, value, ttl=self._local_ttl)

        # a drop of another thread came during the copy and may have missed it
        if self.version(key) != version:
            await self._local.delete(key)

    async def drop(self, keys: Sequence[str]) -> None:
        with self._lock:
            for key in keys:
                self._drops[hash(key) % _STRIPES] += 1

        await self._local.delete_many(keys)

    async def clear(self) -> None:
        with self._lock:
            self._clears += 1

        await self._local.clear()

    async def close(self) -> None:
        await self._local.close()

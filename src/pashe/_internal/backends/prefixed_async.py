from __future__ import annotations

from typing import TYPE_CHECKING, final, override

from pashe._internal.backends.backend_async import AsyncBackend, AsyncScanningBackend

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence


@final
class AsyncPrefixedBackend(AsyncBackend):
    __slots__ = ("_backend", "_prefix")

    def __init__(self, backend: AsyncBackend, prefix: str) -> None:
        self._backend = backend
        self._prefix = prefix

    @property
    def backend(self) -> AsyncBackend:
        """The backend under the prefix, as the user gave it."""
        return self._backend

    @property
    def prefix(self) -> str:
        return self._prefix

    @property
    @override
    def shared_by_processes(self) -> bool:
        return self._backend.shared_by_processes

    @override
    async def get(self, key: str, /) -> bytes | None:
        return await self._backend.get(self._full_key(key))

    @override
    async def get_many(self, keys: Sequence[str], /) -> list[bytes | None]:
        return await self._backend.get_many([self._full_key(key) for key in keys])

    @override
    async def set(
        self,
        key: str,
        value: bytes,
        /,
        *,
        ttl: float | None = None,
    ) -> None:
        await self._backend.set(self._full_key(key), value, ttl=ttl)

    @override
    async def set_many(self, values: Mapping[str, bytes], /, *, ttl: float | None = None) -> None:
        await self._backend.set_many({self._full_key(key): value for key, value in values.items()}, ttl=ttl)

    @override
    async def add(
        self,
        key: str,
        value: bytes,
        /,
        *,
        ttl: float | None = None,
    ) -> bool:
        return await self._backend.add(self._full_key(key), value, ttl=ttl)

    @override
    async def delete(self, key: str, /) -> bool:
        return await self._backend.delete(self._full_key(key))

    @override
    async def delete_if_equals(self, key: str, value: bytes, /) -> bool:
        return await self._backend.delete_if_equals(self._full_key(key), value)

    @override
    async def expire_if_equals(
        self,
        key: str,
        value: bytes,
        ttl: float,
        /,
    ) -> bool:
        return await self._backend.expire_if_equals(self._full_key(key), value, ttl)

    @override
    async def delete_many(self, keys: Sequence[str], /) -> int:
        return await self._backend.delete_many([self._full_key(key) for key in keys])

    @override
    async def incr(
        self,
        key: str,
        by: int,
        /,
        *,
        ttl: float | None = None,
    ) -> int:
        return await self._backend.incr(self._full_key(key), by, ttl=ttl)

    @override
    async def expire(self, key: str, ttl: float, /) -> bool:
        return await self._backend.expire(self._full_key(key), ttl)

    @override
    async def ttl(self, key: str, /) -> float | None:
        return await self._backend.ttl(self._full_key(key))

    async def delete_starting_with(self, start: str, /, *, sparing: str = "") -> int:
        """As delete_starting_with of the backend under the prefix, both starts under it; "" spares nothing.

        TypeError when that backend cannot find its keys, as a memcached or a near cache cannot.
        """
        if not isinstance(self._backend, AsyncScanningBackend):
            msg = (
                f"{type(self._backend).__name__} cannot find its keys: delete_all needs a subclass of "
                f"{AsyncScanningBackend.__name__}"
            )
            raise TypeError(msg)
        spared = self._full_key(sparing) if sparing else ""
        return await self._backend.delete_starting_with(self._full_key(start), sparing=spared)

    @override
    async def ping(self) -> None:
        await self._backend.ping()

    @override
    async def open(self) -> None:
        await self._backend.open()

    @override
    async def aclose(self) -> None:
        await self._backend.aclose()

    def _full_key(self, key: str) -> str:
        return self._prefix + key

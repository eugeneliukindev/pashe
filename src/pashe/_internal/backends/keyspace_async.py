from __future__ import annotations

from typing import TYPE_CHECKING, final, override

from pashe._internal.backends.backend_async import AsyncBackend
from pashe.errors import ClosedError

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence


@final
class AsyncKeyspaceBackend(AsyncBackend):
    """A backend under a prefix, as a cache, locks and a rate limiter reach it.

    It opens on its first command, or before with open. Close puts a closed backend in its place, which refuses
    every command, as a closed client of httpx refuses.
    """

    __slots__ = ("_backend", "_given", "_owner", "_prefix")

    def __init__(self, backend: AsyncBackend, prefix: str, *, owner: str) -> None:
        """owner: what ClosedError names, such as "Cache"."""
        self._given = backend
        self._backend = backend  # where the commands go: _AsyncClosedBackend after close
        self._prefix = prefix
        self._owner = owner

    @property
    def backend(self) -> AsyncBackend:
        """The backend under the prefix, closed or not."""
        return self._given

    @property
    def prefix(self) -> str:
        return self._prefix

    @property
    @override
    def shared_by_processes(self) -> bool:
        return self._given.shared_by_processes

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
    async def delete_many(self, keys: Sequence[str], /) -> int:
        return await self._backend.delete_many([self._full_key(key) for key in keys])

    @override
    async def delete_all(self, start: str = "", /, *, but: str = "") -> int:
        """As delete_all of the backend under the prefix: start and but are under it; but "" keeps nothing."""
        spared = self._full_key(but) if but else ""
        return await self._backend.delete_all(self._full_key(start), but=spared)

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

    @override
    async def set_if_equals(
        self,
        key: str,
        value: bytes,
        new_value: bytes,
        /,
        *,
        ttl: float | None = None,
    ) -> bool:
        return await self._backend.set_if_equals(self._full_key(key), value, new_value, ttl=ttl)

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
    async def ping(self) -> None:
        await self._backend.ping()

    @override
    async def open(self) -> None:
        """Connect before the first command, which would otherwise; once closed, refuse."""
        await self._backend.open()

    @override
    async def close(self) -> None:
        """Refuse every command from now on; the backend stays open, as it belongs to whoever made it."""
        self._backend = _AsyncClosedBackend(self._owner)

    def _full_key(self, key: str) -> str:
        return self._prefix + key


@final
class _AsyncClosedBackend(AsyncBackend):
    """Where the commands of a closed cache, locks or rate limiter go: each one is refused."""

    __slots__ = ("_owner",)

    def __init__(self, owner: str) -> None:
        self._owner = owner

    @override
    async def get_many(self, keys: Sequence[str], /) -> list[bytes | None]:
        raise ClosedError(self._owner)  # noqa: WPS204 - every command of a closed backend is refused alike

    @override
    async def set_many(self, values: Mapping[str, bytes], /, *, ttl: float | None = None) -> None:
        raise ClosedError(self._owner)

    @override
    async def add(
        self,
        key: str,
        value: bytes,
        /,
        *,
        ttl: float | None = None,
    ) -> bool:
        raise ClosedError(self._owner)

    @override
    async def delete(self, key: str, /) -> bool:
        raise ClosedError(self._owner)

    @override
    async def delete_all(self, start: str = "", /, *, but: str = "") -> int:
        raise ClosedError(self._owner)

    @override
    async def incr(
        self,
        key: str,
        by: int,
        /,
        *,
        ttl: float | None = None,
    ) -> int:
        raise ClosedError(self._owner)

    @override
    async def expire(self, key: str, ttl: float, /) -> bool:
        raise ClosedError(self._owner)

    @override
    async def ttl(self, key: str, /) -> float | None:
        raise ClosedError(self._owner)

    @override
    async def set_if_equals(
        self,
        key: str,
        value: bytes,
        new_value: bytes,
        /,
        *,
        ttl: float | None = None,
    ) -> bool:
        raise ClosedError(self._owner)

    @override
    async def delete_if_equals(self, key: str, value: bytes, /) -> bool:
        raise ClosedError(self._owner)

    @override
    async def expire_if_equals(
        self,
        key: str,
        value: bytes,
        ttl: float,
        /,
    ) -> bool:
        raise ClosedError(self._owner)

    @override
    async def ping(self) -> None:
        raise ClosedError(self._owner)

    @override
    async def open(self) -> None:
        raise ClosedError(self._owner)

    @override
    async def close(self) -> None:
        """Closed already: a second close does nothing."""

# flake8: noqa: WPS201 - a near cache joins two backends, its copies, its peers and the hooks
from __future__ import annotations

import contextlib
import functools
import warnings
from typing import TYPE_CHECKING, final, override

from pashe._internal.backends.backend_async import AsyncBackend
from pashe._internal.backends.memory_async import AsyncMemoryBackend
from pashe._internal.backends.near.copies_async import AsyncCopies
from pashe._internal.backends.near.peers_async import AsyncNoOpPeers, AsyncPeers
from pashe._internal.backoff import Backoff
from pashe._internal.buses.bus_async import AsyncInvalidationBus
from pashe._internal.checks import parse_positive_seconds, validate_type
from pashe._internal.hooks import Hooks
from pashe.errors import OneProcessWarning
from pashe.hooks import Hook, NearClearEvent, NearReadEvent

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping, Sequence

    from pashe.options import Duration


@final
class AsyncNearCacheBackend(AsyncBackend):
    """Reads through local, then shared: a small cache in memory in front of a shared one.

    Another near cache keeps answering with its copy of a key this one changed for up to local_ttl,
    unless a bus tells it at once. With one, a process has copies only while it is subscribed to the
    bus, and begins each subscription with none: its first read subscribes, in a task of the running loop, or
    in a thread on the sync side. Closing it unsubscribes and closes both backends.

    pashe.contrib.redis shows one in front of Redis, with a bus.

    Examples:
        A write past the near cache, as by another process, goes unseen while the copy lives. A
        memory backend stands in for Redis here, so the near cache warns with OneProcessWarning.

        >>> from pashe.backends import AsyncMemoryBackend, AsyncNearCacheBackend
        >>> shared = AsyncMemoryBackend()
        >>> near = AsyncNearCacheBackend(AsyncMemoryBackend(max_entries=1000), shared, local_ttl=5)
        >>> await near.set("user:1", b"Ada")
        >>> await near.get("user:1")
        b'Ada'
        >>> await shared.set("user:1", b"Grace")
        >>> await near.get("user:1")
        b'Ada'
        >>> await near.close()
    """

    __slots__ = ("_copies", "_hooks", "_peers", "_shared")

    def __init__(
        self,
        local: AsyncMemoryBackend,
        shared: AsyncBackend,
        /,
        *,
        local_ttl: Duration = 5,
        bus: AsyncInvalidationBus | None = None,
        resubscribe: Backoff = Backoff(),  # noqa: WPS404 - frozen, safe to share
        hooks: list[Hook] | tuple[Hook, ...] = (),
    ) -> None:
        """Create a near cache.

        Args:
            local: where copies live; its limits bound them.
            shared: where entries live for every cache.
            local_ttl: how long a copy read from shared is kept in local: seconds or a timedelta.
            bus: tells the other near caches which keys this one changed, and brings theirs; none by
                default: a copy of a key another one changed lives out local_ttl.
            resubscribe: how long it waits before it subscribes again after it lost the bus; until then it
                has no copies and reads shared.
            hooks: what the near cache tells of its reads and of its copies dropped at once, for
                metrics; give it the hooks of the cache over it to see both.

        Raises:
            TypeError: an argument is not of the type its annotation names.
            InvalidOptionsError: local_ttl is not positive.
        """
        validate_type("local", local, AsyncMemoryBackend)
        validate_type("shared", shared, AsyncBackend)
        local_ttl = parse_positive_seconds("local_ttl", local_ttl, "how long a copy is kept")
        validate_type("bus", bus, AsyncInvalidationBus | None)
        if not shared.shared_by_processes:
            msg = (
                f"a near cache stores copies of shared in this process, but {type(shared).__name__} lives "
                "in this process too: the copies add nothing, so use it alone, or a shared backend"
            )
            warnings.warn(msg, OneProcessWarning, stacklevel=2)

        self._shared = shared
        self._hooks = Hooks(hooks)
        self._copies = AsyncCopies(local, local_ttl)
        self._peers: AsyncPeers | AsyncNoOpPeers = (
            AsyncNoOpPeers() if bus is None else AsyncPeers(bus, self._on_changed, self._hooks, resubscribe=resubscribe)
        )

    @property
    @override
    def shared_by_processes(self) -> bool:
        return self._shared.shared_by_processes

    @property
    @override
    def without_copies(self) -> AsyncBackend:
        return self._shared

    @override
    async def get_many(self, keys: Sequence[str], /) -> list[bytes | None]:
        # with nobody to tell that a copy is old, none answers and none is stored
        if not self._peers.receives_every_change():
            self._hooks.on_near_read(NearReadEvent(from_local=0, from_shared=len(keys)))
            return await self._shared.get_many(keys)

        values = await self._copies.get_many(keys)
        missing = [(index, key) for index, key in enumerate(keys) if values[index] is None]
        self._hooks.on_near_read(NearReadEvent(from_local=len(keys) - len(missing), from_shared=len(missing)))
        if not missing:
            return values

        # before the read: a drop that comes meanwhile changes them
        versions = [self._copies.version(key) for _, key in missing]
        read = await self._shared.get_many([key for _, key in missing])
        for (index, key), value, version in zip(missing, read, versions, strict=True):
            if value is not None:
                values[index] = value
                await self._copies.set(key, value, version=version)  # noqa: WPS476 - memory, nothing to win at once
        return values

    @override
    async def set(
        self,
        key: str,
        value: bytes,
        /,
        *,
        ttl: float | None = None,
    ) -> None:
        await self._change([key], functools.partial(self._shared.set, key, value, ttl=ttl))

    @override
    async def set_many(self, values: Mapping[str, bytes], /, *, ttl: float | None = None) -> None:
        await self._change(list(values), functools.partial(self._shared.set_many, values, ttl=ttl))

    @override
    async def add(
        self,
        key: str,
        value: bytes,
        /,
        *,
        ttl: float | None = None,
    ) -> bool:
        return await self._change([key], functools.partial(self._shared.add, key, value, ttl=ttl))

    @override
    async def delete(self, key: str, /) -> bool:
        return await self._change([key], functools.partial(self._shared.delete, key))

    @override
    async def delete_many(self, keys: Sequence[str], /) -> int:
        return await self._change(keys, functools.partial(self._shared.delete_many, keys))

    @override
    async def delete_all(self, start: str = "", /, *, but: str = "") -> int:
        """As the contract says, in the shared backend; every near cache, here and by the bus, drops every copy."""
        try:
            return await self._shared.delete_all(start, but=but)
        finally:
            await self._copies.clear()
            await self._peers.publish(None)

    @override
    async def incr(
        self,
        key: str,
        by: int,
        /,
        *,
        ttl: float | None = None,
    ) -> int:
        return await self._change([key], functools.partial(self._shared.incr, key, by, ttl=ttl))

    @override
    async def expire(self, key: str, ttl: float, /) -> bool:
        return await self._change([key], functools.partial(self._shared.expire, key, ttl))

    @override
    async def ttl(self, key: str, /) -> float | None:
        return await self._shared.ttl(key)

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
        return await self._change([key], functools.partial(self._shared.set_if_equals, key, value, new_value, ttl=ttl))

    @override
    async def delete_if_equals(self, key: str, value: bytes, /) -> bool:
        return await self._change([key], functools.partial(self._shared.delete_if_equals, key, value))

    @override
    async def expire_if_equals(
        self,
        key: str,
        value: bytes,
        ttl: float,
        /,
    ) -> bool:
        return await self._shared.expire_if_equals(key, value, ttl)

    @override
    async def ping(self) -> None:
        await self._shared.ping()

    @override
    async def open(self) -> None:
        """Open shared, and subscribe to the bus, if any: it returns once the bus answered or failed."""
        await self._shared.open()
        await self._peers.open()

    @override
    async def close(self) -> None:
        """Unsubscribe from the bus, and close both backends; the bus shares a client, so it stays open.

        Each is closed even when one before it fails; the error of the last one that failed is raised.
        """
        async with contextlib.AsyncExitStack() as closing:
            closing.push_async_callback(self._shared.close)
            closing.push_async_callback(self._copies.close)
            closing.push_async_callback(self._peers.close)

    async def _change[T](self, keys: Sequence[str], write: Callable[[], Awaitable[T]]) -> T:
        # a write that failed may have changed them; one that answers False did not
        changed: object = None
        try:
            answer = await write()
            changed = answer
        finally:
            await self._copies.drop(keys)
            if keys and changed is not False:
                await self._peers.publish(keys)
        return answer

    async def _on_changed(self, keys: Sequence[str] | None) -> None:
        if keys is None:
            await self._copies.clear()
            self._hooks.on_near_clear(NearClearEvent())
        else:
            await self._copies.drop(keys)

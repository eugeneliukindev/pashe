# flake8: noqa: WPS201 - a near cache joins two backends, a bus and the hooks
from __future__ import annotations

import contextlib
import functools
import os
import threading
import warnings
import weakref
from typing import TYPE_CHECKING, Final, final, override

from pashe._internal.async_.backends.backend import AsyncBackend
from pashe._internal.async_.backends.memory import AsyncMemoryBackend
from pashe._internal.async_.backends.near.bus import AsyncInvalidationBus
from pashe._internal.async_.backends.near.subscription import AsyncSubscription
from pashe._internal.checks import parse_positive_seconds, validate_type
from pashe._internal.hooks import Hooks
from pashe.errors import BackendError, OneProcessWarning, ValueTooLargeError
from pashe.hooks import Failure, Hook, NearRead, Operation
from pashe.options import Invalidation

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping, Sequence

    from pashe.options import Duration


_STRIPES: Final = 256


@final
class AsyncNearCacheBackend(AsyncBackend):
    """Reads through local, then shared: a small cache in memory in front of a shared one.

    Another near cache keeps answering with its copy of a key this one changed for up to local_ttl,
    unless a bus tells it at once. The near cache subscribes to its bus with the first copy it keeps, in
    a task of the running loop, so it serves the loop of that first copy; the sync side does it
    in a thread of its own. Closing it unsubscribes and closes both backends.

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
        >>> await near.aclose()
    """

    __slots__ = (
        "__weakref__",
        "_bus_lost",
        "_closed",
        "_copy_versions",
        "_forked",
        "_hooks",
        "_invalidation",
        "_local",
        "_local_ttl",
        "_publish_failed",
        "_shared",
        "_subscribe_lock",
        "_subscription",
    )

    def __init__(
        self,
        local: AsyncMemoryBackend,
        shared: AsyncBackend,
        /,
        *,
        local_ttl: Duration = 5,
        invalidation: Invalidation[AsyncInvalidationBus] | None = None,
        hooks: list[Hook] | tuple[Hook, ...] = (),
    ) -> None:
        """Create a near cache.

        Args:
            local: where copies live; its limits bound them.
            shared: where entries live for every cache.
            local_ttl: how long a copy read from shared is kept in local: seconds or a timedelta.
            invalidation: how this near cache tells the others which keys it changed, and receives theirs;
                none by default: a copy of a key another one changed lives out local_ttl.
            hooks: what the near cache tells of its reads and of its copies dropped at once, for
                metrics; give it the hooks of the cache over it to see both.

        Raises:
            TypeError: an argument is not of the type its annotation names.
            InvalidOptionsError: local_ttl is not positive.
        """
        validate_type("local", local, AsyncMemoryBackend)
        validate_type("shared", shared, AsyncBackend)
        local_ttl = parse_positive_seconds("local_ttl", local_ttl, "how long a copy is kept")
        validate_type("invalidation", invalidation, Invalidation | None)
        if invalidation is not None:
            validate_type("Invalidation.bus", invalidation.bus, AsyncInvalidationBus)
        if not shared.shared_by_processes:
            msg = (
                f"a near cache keeps copies of shared in this process, but {type(shared).__name__} lives "
                "in this process too: the copies add nothing, so use it alone, or a shared backend"
            )
            warnings.warn(msg, OneProcessWarning, stacklevel=2)

        self._local = local
        self._shared = shared
        self._local_ttl = local_ttl
        self._invalidation = invalidation
        self._hooks = Hooks(hooks)

        self._copy_versions = _CopyVersions()
        self._subscribe_lock = threading.Lock()
        self._subscription: AsyncSubscription | None = None
        # a read after aclose starts no subscription that nothing would stop
        self._closed = False
        self._publish_failed = False
        self._bus_lost = False
        self._forked = False
        # Windows has no fork
        if hasattr(os, "register_at_fork"):
            os.register_at_fork(after_in_child=functools.partial(_call_if_alive, weakref.WeakMethod(self._start_over)))

    @property
    @override
    def shared_by_processes(self) -> bool:
        return self._shared.shared_by_processes

    @override
    async def get(self, key: str, /) -> bytes | None:
        await self._clear_copies_of_parent()
        copy = await self._local.get(key)
        self._hooks.on_near_read(
            NearRead(from_local=0, from_shared=1) if copy is None else NearRead(from_local=1, from_shared=0)
        )
        if copy is not None:
            return copy

        # before the read: a drop that comes meanwhile changes it
        version = self._copy_versions.version(key)
        value = await self._shared.get(key)
        await self._set_copy(key, value, version)
        return value

    @override
    async def get_many(self, keys: Sequence[str], /) -> list[bytes | None]:
        await self._clear_copies_of_parent()
        found = await self._local.get_many(keys)
        indexes = [index for index, value in enumerate(found) if value is None]
        self._hooks.on_near_read(NearRead(from_local=len(keys) - len(indexes), from_shared=len(indexes)))
        if not indexes:
            return found

        missing = [keys[index] for index in indexes]
        versions = [self._copy_versions.version(key) for key in missing]
        values = await self._shared.get_many(missing)
        for index, key, version, value in zip(indexes, missing, versions, values, strict=True):
            found[index] = value
            await self._set_copy(key, value, version)  # noqa: WPS476 - memory, nothing to win at once
        return found

    @override
    async def set(
        self,
        key: str,
        value: bytes,
        /,
        *,
        ttl: float | None = None,
    ) -> None:
        try:
            await self._shared.set(key, value, ttl=ttl)
        finally:
            await self._delete_copies(key)

    @override
    async def set_many(self, values: Mapping[str, bytes], /, *, ttl: float | None = None) -> None:
        try:
            await self._shared.set_many(values, ttl=ttl)
        finally:
            await self._delete_copies(*values)

    @override
    async def add(
        self,
        key: str,
        value: bytes,
        /,
        *,
        ttl: float | None = None,
    ) -> bool:
        return await self._change_shared(key, functools.partial(self._shared.add, key, value, ttl=ttl))

    @override
    async def delete(self, key: str, /) -> bool:
        return await self._change_shared(key, functools.partial(self._shared.delete, key))

    @override
    async def delete_if_equals(self, key: str, value: bytes, /) -> bool:
        return await self._change_shared(key, functools.partial(self._shared.delete_if_equals, key, value))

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
    async def delete_many(self, keys: Sequence[str], /) -> int:
        try:
            return await self._shared.delete_many(keys)
        finally:
            await self._delete_copies(*keys)

    @override
    async def incr(
        self,
        key: str,
        by: int,
        /,
        *,
        ttl: float | None = None,
    ) -> int:
        try:
            return await self._shared.incr(key, by, ttl=ttl)
        finally:
            await self._delete_copies(key)

    @override
    async def expire(self, key: str, ttl: float, /) -> bool:
        return await self._change_shared(key, functools.partial(self._shared.expire, key, ttl))

    @override
    async def ttl(self, key: str, /) -> float | None:
        return await self._shared.ttl(key)

    @override
    async def ping(self) -> None:
        await self._shared.ping()

    @override
    async def aclose(self) -> None:
        """Unsubscribe from the bus, and close both backends; the bus shares a client, so it stays open.

        Each is closed even when one before it fails; the error of the last one that failed is raised.
        """
        with self._subscribe_lock:
            self._closed = True
            subscription = self._subscription
            self._subscription = None
        async with contextlib.AsyncExitStack() as closing:
            closing.push_async_callback(self._shared.aclose)
            closing.push_async_callback(self._local.aclose)
            if subscription is not None:
                closing.push_async_callback(subscription.stop)

    async def _set_copy(
        self,
        key: str,
        value: bytes | None,
        version: int,
    ) -> None:
        """A copy of what the shared backend answered, unless key was dropped since version was read."""
        # no copy while the bus is lost: nothing would tell that it changed
        if value is None or self._bus_lost or self._copy_versions.version(key) != version:
            return
        self._subscribe_once()
        try:
            await self._local.set(key, value, ttl=self._local_ttl)
        except ValueTooLargeError:
            return
        # a drop of another thread came during the copy and may have missed it
        if self._copy_versions.version(key) != version:
            await self._local.delete(key)

    async def _delete_copies(self, *keys: str, publish: bool = True) -> None:
        if not keys:
            return
        self._copy_versions.advance(keys)
        await self._local.delete_many(keys)
        if not publish or self._invalidation is None:
            return
        try:
            # a drop that did not reach them: they drop every copy, as after a reconnect
            if self._publish_failed:
                await self._invalidation.bus.publish(None)
                self._publish_failed = False
            await self._invalidation.bus.publish(keys)
        except BackendError as error:
            # until a publish goes through, the others keep their copies up to local_ttl
            self._publish_failed = True
            self._hooks.on_error(Failure(Operation.PUBLISH, keys[0] if len(keys) == 1 else "", error))

    async def _change_shared(self, key: str, write: Callable[[], Awaitable[bool]]) -> bool:
        # a write that failed may have changed key
        changed = True
        try:
            changed = await write()
        finally:
            await self._delete_copies(key, publish=changed)
        return changed

    def _subscribe_once(self) -> None:
        """Subscribe to the bus with the first copy: before it, there is nothing it could drop.

        A copy kept before the bus subscribes is safe: once subscribed, the bus drops every copy.
        """
        if self._subscription is not None or self._invalidation is None:
            return
        with self._subscribe_lock:
            if self._closed:
                return
            if self._subscription is None:
                subscription = AsyncSubscription(self._invalidation, self._on_invalidation, self._on_bus_failure)
                subscription.start()
                self._subscription = subscription

    async def _on_invalidation(self, keys: list[str] | None) -> None:
        if keys is None:
            await self._clear_copies()
            # only then, and not on an empty list, which a bus may yield before it is subscribed
            self._bus_lost = False
        elif keys:
            self._copy_versions.advance(keys)
            await self._local.delete_many(keys)

    async def _on_bus_failure(self, error: Exception) -> None:
        """The bus is lost, or it or dropping what it told has a bug: every copy goes, as one may be stale."""
        self._bus_lost = True
        # a lost bus is no bug, and the near cache subscribes again; first: told even when clear fails
        if not isinstance(error, BackendError):
            self._hooks.on_error(Failure(Operation.SUBSCRIBE, "", error))
        await self._clear_copies()

    async def _clear_copies_of_parent(self) -> None:
        if self._forked:
            await self._clear_copies()
            self._forked = False

    def _start_over(self) -> None:
        """In a process just forked: it has the copies of its parent, and not the thread that received what changed."""
        self._forked = True
        self._subscription = None
        # a thread of the parent may have held it
        self._subscribe_lock = threading.Lock()

    async def _clear_copies(self) -> None:
        self._copy_versions.advance(None)
        await self._local.clear()
        self._hooks.on_near_clear()


@final
class _CopyVersions:
    __slots__ = ("_all", "_lock", "_stripes")

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._all = 0
        self._stripes = [0] * _STRIPES  # noqa: WPS435 - ints are immutable: no item is shared

    def version(self, key: str) -> int:
        return self._all + self._stripes[hash(key) % _STRIPES]

    def advance(self, keys: Sequence[str] | None) -> None:
        with self._lock:
            if keys is None:
                self._all += 1
                return
            for key in keys:
                self._stripes[hash(key) % _STRIPES] += 1


def _call_if_alive(method: weakref.WeakMethod[Callable[[], None]]) -> None:
    """What runs after a fork is registered for good: it holds no near cache that is gone."""
    alive = method()
    if alive is not None:
        alive()

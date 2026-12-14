"""What the tests of both sides share: fakes of a clock, a backend and a source, and calls of either side.

Tests import it as tests.harness.helpers, with the stores of tests.harness.stores and the servers of tests.harness.catalog.
"""

from __future__ import annotations

import asyncio
import importlib.util
import inspect
import pathlib
import queue
import threading
import time
from typing import TYPE_CHECKING, Any, Final, overload, override

from pashe import AsyncCache, AsyncLocks, AsyncRateLimiter, Cache, Locks, RateLimiter
from pashe.backends import (
    AsyncBackend,
    AsyncMemoryBackend,
    AsyncNearCacheBackend,
    Backend,
    MemoryBackend,
    NearCacheBackend,
)
from pashe.buses import InvalidationBus
from pashe.codecs import JSONCodec
from pashe.errors import BackendError
from pashe.hooks import Hook

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Generator, Mapping, Sequence

    from pashe.codecs import Codec
    from pashe.hooks import CacheStatus, CallEvent, ErrorEvent

# of one side, for a test of name_async.py and the name_sync.py unasyncd makes of it
type NewAsyncBackend = Callable[[], AsyncBackend]
type NewBackend = Callable[[], Backend]
type NewAsyncCache = Callable[..., AsyncCache]
type NewCache = Callable[..., Cache]
type NewAsyncLocks = Callable[..., AsyncLocks]
type NewLocks = Callable[..., Locks]
type NewAsyncLimiter = Callable[..., AsyncRateLimiter]
type NewLimiter = Callable[..., RateLimiter]

# A sync call that waits in the loop, as for a busy file, blocks it for seconds; a busy machine of CI
# stalls it for a fifth of a second, the default of pyleak, as it opens a file.
LOOP_BLOCK_SECONDS: Final = 1.0


class UserNotFoundError(LookupError):
    """What a load of a user raises for an id it lacks: the error a NotFound caches."""


class Clock:
    """Wall-clock seconds that move only when a test moves them."""

    __slots__ = ("now",)

    def __init__(self) -> None:
        self.now = 1_000_000.0

    def __call__(self) -> float:
        return self.now


class RecordingHook(Hook):
    """A hook that keeps what a cache tells it."""

    __slots__ = ("errors", "events")

    def __init__(self) -> None:
        self.events: list[CallEvent] = []
        self.errors: list[ErrorEvent] = []

    @property
    def statuses(self) -> list[CacheStatus]:
        """How each call was answered, in order."""
        return [event.status for event in self.events]

    @override
    def on_call(self, event: CallEvent, /) -> None:
        self.events.append(event)

    @override
    def on_error(self, event: ErrorEvent, /) -> None:
        self.errors.append(event)


class MemoryBus(InvalidationBus):
    """A bus in memory: every reader of the wire hears every message, the sender too, as with Redis.

    A reader is on the wire from the call of changes. publish returns once every reader handled the
    message, so a test reads what the drop left at once, as it did when a bus called back.
    """

    def __init__(self) -> None:
        self._readers: list[queue.Queue[tuple[list[str] | None, threading.Event]]] = []

    @property
    def readers(self) -> int:
        """How many readers are on the wire: a near cache that closed is not."""
        return len(self._readers)

    @override
    def publish(self, keys: Sequence[str] | None, /) -> None:
        handled: list[threading.Event] = []
        for reader in list(self._readers):
            done = threading.Event()
            reader.put((None if keys is None else list(keys), done))
            handled.append(done)
        for done in handled:
            done.wait(timeout=5)

    @override
    def subscribe(self) -> Generator[list[str] | None]:
        reader: queue.Queue[tuple[list[str] | None, threading.Event]] = queue.Queue()
        self._readers.append(reader)
        return self._read(reader)

    def _read(self, reader: queue.Queue[tuple[list[str] | None, threading.Event]]) -> Generator[list[str] | None]:
        try:
            yield None
            while True:
                try:
                    message = reader.get(timeout=0.05)
                except queue.Empty:
                    yield []
                    continue
                keys, done = message
                try:
                    yield keys
                finally:
                    done.set()
        finally:
            self._readers.remove(reader)
            while not reader.empty():
                reader.get_nowait()[1].set()


class FailingMemoryBackend(MemoryBackend):
    """A memory backend whose reads and writes fail while down is set, as a backend that is down."""

    __slots__ = ("down",)

    def __init__(self) -> None:
        super().__init__()

        self.down = False

    @override
    def get(self, key: str, /) -> bytes | None:
        self._check()
        return super().get(key)

    @override
    def get_many(self, keys: Sequence[str], /) -> list[bytes | None]:
        self._check()
        return super().get_many(keys)

    @override
    def set(
        self,
        key: str,
        value: bytes,
        /,
        *,
        ttl: float | None = None,
    ) -> None:
        self._check()
        super().set(key, value, ttl=ttl)

    @override
    def set_many(self, values: Mapping[str, bytes], /, *, ttl: float | None = None) -> None:
        self._check()
        super().set_many(values, ttl=ttl)

    @override
    def incr(
        self,
        key: str,
        by: int,
        /,
        *,
        ttl: float | None = None,
    ) -> int:
        self._check()
        return super().incr(key, by, ttl=ttl)

    def _check(self) -> None:
        if self.down:
            msg = "the backend is down"
            raise BackendError(msg)


class AsyncFailingMemoryBackend(AsyncMemoryBackend):
    """The async side of FailingMemoryBackend."""

    __slots__ = ("down",)

    def __init__(self) -> None:
        super().__init__()

        self.down = False

    @override
    async def get(self, key: str, /) -> bytes | None:
        self._check()
        return await super().get(key)

    @override
    async def get_many(self, keys: Sequence[str], /) -> list[bytes | None]:
        self._check()
        return await super().get_many(keys)

    @override
    async def set(
        self,
        key: str,
        value: bytes,
        /,
        *,
        ttl: float | None = None,
    ) -> None:
        self._check()
        await super().set(key, value, ttl=ttl)

    @override
    async def set_many(self, values: Mapping[str, bytes], /, *, ttl: float | None = None) -> None:
        self._check()
        await super().set_many(values, ttl=ttl)

    @override
    async def incr(
        self,
        key: str,
        by: int,
        /,
        *,
        ttl: float | None = None,
    ) -> int:
        self._check()
        return await super().incr(key, by, ttl=ttl)

    def _check(self) -> None:
        if self.down:
            msg = "the backend is down"
            raise BackendError(msg)


class WritesFail(FailingMemoryBackend):
    """Reads work until down is set; writes fail while writes_broken is."""

    def __init__(self) -> None:
        super().__init__()

        self.writes_broken = False

    @override
    def set(
        self,
        key: str,
        value: bytes,
        /,
        *,
        ttl: float | None = None,
    ) -> None:
        if self.writes_broken:
            msg = "the backend refuses writes"
            raise BackendError(msg)
        super().set(key, value, ttl=ttl)

    @override
    def set_many(self, values: Mapping[str, bytes], /, *, ttl: float | None = None) -> None:
        if self.writes_broken:
            msg = "the backend refuses writes"
            raise BackendError(msg)
        super().set_many(values, ttl=ttl)


class Source:
    """A function that counts its calls; it fails or answers from its current state."""

    def __init__(self) -> None:
        self.calls = 0
        self.version = 1
        self.error: Exception | None = None

    def __call__(self, user_id: int) -> dict[str, int]:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return {"id": user_id, "version": self.version}


def wait_subscribed(near: NearCacheBackend) -> None:
    """Wait until near is subscribed to its bus: only then it has copies."""
    peers = near._peers  # noqa: SLF001 - a read that is not copied tells nothing of when it will be
    deadline = time.monotonic() + 5
    while not peers.receives_every_change():
        assert time.monotonic() < deadline
        time.sleep(0.001)


async def await_subscribed(near: AsyncNearCacheBackend) -> None:
    """As wait_subscribed, of an async near cache."""
    peers = near._peers  # noqa: SLF001 - as above
    async with asyncio.timeout(5):
        while not peers.receives_every_change():  # noqa: ASYNC110 - polls what a message of the bus changes
            await asyncio.sleep(0.001)


def keys_apart(template: str) -> tuple[int, int]:
    """Return two numbers whose keys a cache tells apart as it watches for writes: its slots are few, and keys may share one."""
    slots = 1024
    other = next(
        number for number in range(2, slots) if (hash(template.format(number)) - hash(template.format(1))) % slots
    )
    return 1, other


@overload
async def call[**P, R](
    function: Callable[P, Awaitable[R]],
    /,
    *args: P.args,
    **kwargs: P.kwargs,
) -> R: ...


@overload
async def call[**P, R](
    function: Callable[P, Awaitable[R]] | Callable[P, R],
    /,
    *args: P.args,
    **kwargs: P.kwargs,
) -> R: ...


async def call(
    function: Callable[..., object],
    /,
    *args: object,
    **kwargs: object,
) -> object:
    """Call a function of either side and return its result."""
    result = function(*args, **kwargs)
    return await result if inspect.isawaitable(result) else result


def open_sockets() -> int:
    """The sockets the process holds open: a socket left open is only found by the garbage collector."""
    sockets = 0
    for fd in pathlib.Path("/proc/self/fd").iterdir():
        try:
            sockets += str(fd.readlink()).startswith("socket:")
        except FileNotFoundError:
            continue
    return sockets


def settled(cache: Cache) -> None:
    """Wait for the refreshes the cache runs in the background, as its close does, and leave it open."""
    background: Any = cache._background  # noqa: SLF001 - what close waits for, without closing
    if background._executor is not None:  # noqa: SLF001
        background._executor.shutdown(wait=True)  # noqa: SLF001
        background._executor = None  # noqa: SLF001 - the next refresh starts a pool of its own


async def asettled(cache: AsyncCache) -> None:
    """As settled, of the async side: the tasks of its refreshes."""
    background: Any = cache._background  # noqa: SLF001 - what close waits for, without closing
    await asyncio.gather(*background._tasks, return_exceptions=True)  # noqa: SLF001


def json_codecs() -> list[Codec]:
    """Return the codecs of plain JSON: JSONCodec, and OrjsonCodec where meteorjson is installed.

    meteorjson has no build for a Python without the GIL, so the tests run there without it.
    """
    codecs: list[Codec] = [JSONCodec()]
    if importlib.util.find_spec("meteorjson") is not None:
        from pashe.contrib.orjson import OrjsonCodec  # noqa: PLC0415 - imported only where meteorjson is installed

        codecs.append(OrjsonCodec())
    return codecs

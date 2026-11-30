"""The reloads apart from the call they answer: who waits for one, and who hears of its error."""

from __future__ import annotations

import asyncio
import time
from typing import TYPE_CHECKING, Any, override

import pytest

from pashe.backends import AsyncMemoryBackend, MemoryBackend
from pashe.errors import BackendError
from pashe.hooks import CacheStatus, Operation
from pashe.options import Stale
from tests.harness.helpers import RecordingHook, call, close

if TYPE_CHECKING:
    from collections.abc import Callable

    from pashe.hooks import Failure, Outcome
    from tests.harness.helpers import Clock, EitherBackend, EitherCache, Side

_LOCK = "__revalidation:user"
_IN_BACKGROUND = Stale(while_revalidate=600)
_IF_SLOW = Stale(if_slow=600, slow_after=0.05)
_PROMPT = Stale(if_slow=600, slow_after=5)


class _NoLocks(MemoryBackend):
    """A memory backend that takes no lock of a reload while down."""

    down = False

    @override
    def set_if_absent(
        self,
        key: str,
        value: bytes,
        /,
        *,
        ttl: float | None = None,
    ) -> bool:
        if self.down and key == _LOCK:
            msg = "no lock"
            raise BackendError(msg)
        return super().set_if_absent(key, value, ttl=ttl)


class _AsyncNoLocks(AsyncMemoryBackend):
    """The async side of _NoLocks."""

    down = False

    @override
    async def set_if_absent(
        self,
        key: str,
        value: bytes,
        /,
        *,
        ttl: float | None = None,
    ) -> bool:
        if self.down and key == _LOCK:
            msg = "no lock"
            raise BackendError(msg)
        return await super().set_if_absent(key, value, ttl=ttl)


class _User:
    """A source whose version, delay and error a test changes between its calls."""

    def __init__(self) -> None:
        self.version = 1
        self.delay = 0.0
        self.error: Exception | None = None
        self.loads = 0

    # Any: the load is def or async def, as the side of the cache it is cached by
    def load_of(self, side: Side) -> Callable[[], Any]:
        def load() -> int:
            time.sleep(self.delay)
            return self._answer()

        async def aload() -> int:
            await asyncio.sleep(self.delay)
            return self._answer()

        return aload if side.is_async else load

    def _answer(self) -> int:
        self.loads += 1
        if self.error is not None:
            raise self.error
        return self.version


class _Scene:
    """A result of version 1 that is stale now, over a source at version 2."""

    def __init__(self, side: Side, clock: Clock) -> None:
        self.side = side
        self.clock = clock
        self.user = _User()
        self.failures: list[Failure] = []
        self.outcomes: list[Outcome] = []
        self.backend: EitherBackend = _AsyncNoLocks() if side.is_async else _NoLocks()
        self.cache: EitherCache = side.new_cache(
            self.backend, clock=clock, hooks=[RecordingHook(outcomes=self.outcomes, failures=self.failures)]
        )
        self.get_user: Any = None

    async def set(self, stale: Stale) -> None:
        self.get_user = self.cache(ttl=60, key="user", stale=stale)(self.user.load_of(self.side))
        await call(self.get_user)
        self.clock.now += 61
        self.user.version = 2
        self.user.loads = 0

    @property
    def status(self) -> CacheStatus:
        return self.outcomes[-1].status

    @property
    def failed(self) -> list[Operation]:
        return [failure.operation for failure in self.failures]


@pytest.fixture
def scene(side: Side, clock: Clock) -> _Scene:
    return _Scene(side, clock)


@pytest.mark.parametrize("stale", [_IN_BACKGROUND, _PROMPT], ids=["while_revalidate", "if_slow"])
async def test_a_reload_of_another_process_is_not_run_again(scene: _Scene, stale: Stale) -> None:
    await scene.set(stale)
    await call(scene.backend.set, _LOCK, b"another process")

    answered = await call(scene.get_user)
    await close(scene.cache)

    assert answered == 1
    assert scene.user.loads == 0


async def test_a_background_reload_is_not_run_without_its_lock(scene: _Scene) -> None:
    await scene.set(_IN_BACKGROUND)
    assert isinstance(scene.backend, _NoLocks | _AsyncNoLocks)
    scene.backend.down = True

    answered = await call(scene.get_user)
    await close(scene.cache)

    assert answered == 1
    assert scene.user.loads == 0
    assert scene.failed == [Operation.REVALIDATION_LOCK]


async def test_a_load_a_call_waits_for_runs_without_its_lock(scene: _Scene) -> None:
    await scene.set(_PROMPT)
    assert isinstance(scene.backend, _NoLocks | _AsyncNoLocks)
    scene.backend.down = True

    answered = await call(scene.get_user)

    assert answered == 2
    assert scene.status is CacheStatus.MISS
    assert scene.failed == [Operation.REVALIDATION_LOCK]


async def test_a_closed_cache_reloads_nothing_in_the_background_and_gives_the_lock_back(scene: _Scene) -> None:
    await scene.set(_IN_BACKGROUND)
    await close(scene.cache)

    answered = await call(scene.get_user)

    assert answered == 1
    assert scene.user.loads == 0
    assert await call(scene.backend.get, _LOCK) is None


async def test_a_closed_cache_loads_in_the_call_that_waits(scene: _Scene) -> None:
    await scene.set(_PROMPT)
    await close(scene.cache)

    answered = await call(scene.get_user)

    assert answered == 2
    assert await call(scene.backend.get, _LOCK) is None


async def test_a_closed_cache_raises_the_error_of_the_load_in_the_call_that_waits(scene: _Scene) -> None:
    await scene.set(_PROMPT)
    await close(scene.cache)
    scene.user.error = RuntimeError("down")

    with pytest.raises(RuntimeError, match="down"):
        await call(scene.get_user)

    assert scene.failed == []
    assert await call(scene.backend.get, _LOCK) is None


async def test_a_load_within_slow_after_answers(scene: _Scene) -> None:
    await scene.set(_PROMPT)

    answered = await call(scene.get_user)

    assert answered == 2
    assert scene.status is CacheStatus.MISS


async def test_a_load_past_slow_after_is_kept_for_the_calls_after_it(scene: _Scene) -> None:
    await scene.set(_IF_SLOW)
    scene.user.delay = 0.3

    answered = await call(scene.get_user)
    status = scene.status
    await close(scene.cache)

    assert (answered, status) == (1, CacheStatus.STALE_IF_SLOW)
    assert await call(scene.get_user) == 2
    assert scene.user.loads == 1


async def test_the_hooks_hear_of_a_load_that_failed_past_slow_after(scene: _Scene) -> None:
    await scene.set(_IF_SLOW)
    scene.user.delay = 0.3
    scene.user.error = RuntimeError("down")

    answered = await call(scene.get_user)
    await close(scene.cache)

    assert answered == 1
    assert scene.failed == [Operation.REVALIDATION]


async def test_a_load_that_failed_within_slow_after_raises_into_the_call_alone(scene: _Scene) -> None:
    await scene.set(_PROMPT)
    scene.user.error = RuntimeError("down")

    with pytest.raises(RuntimeError, match="down"):
        await call(scene.get_user)
    await close(scene.cache)

    assert scene.failed == []


async def test_the_hooks_hear_of_a_background_reload_that_failed(scene: _Scene) -> None:
    await scene.set(_IN_BACKGROUND)
    scene.user.error = RuntimeError("down")

    answered = await call(scene.get_user)
    await close(scene.cache)

    assert answered == 1
    assert scene.failed == [Operation.REVALIDATION]


@pytest.mark.parametrize("side", ["async"], indirect=True)
async def test_the_hooks_hear_of_a_load_that_failed_after_its_call_was_cancelled(scene: _Scene) -> None:
    await scene.set(_PROMPT)
    scene.user.delay = 0.1
    scene.user.error = RuntimeError("down")

    waiting = asyncio.ensure_future(scene.get_user())
    await asyncio.sleep(0.02)
    waiting.cancel()
    await asyncio.wait([waiting])
    await close(scene.cache)

    assert waiting.cancelled()
    assert scene.failed == [Operation.REVALIDATION]

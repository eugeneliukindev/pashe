"""The refreshes apart from the call they answer: who waits for one, and who hears of its error."""

from __future__ import annotations

import asyncio
from typing import Any, override

import pytest

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.errors import BackendError, ClosedError
from pashe.hooks import CacheStatus, Operation
from pashe.options import IfSlow, Stale
from tests.harness.helpers import Clock, RecordingHook, asettled

_LOCK = "__refresh_lock:user"
_IN_BACKGROUND = Stale(while_revalidate=600)
_IF_SLOW = Stale(if_slow=IfSlow(600, after=0.05))
_PROMPT = Stale(if_slow=IfSlow(600, after=5))


@pytest.fixture
def scene(clock: Clock) -> _Scene:
    return _Scene(clock)


@pytest.mark.parametrize(
    "stale",
    [
        pytest.param(_IN_BACKGROUND, id="stale-while-revalidate"),
        pytest.param(_PROMPT, id="stale-if-slow"),
    ],
)
async def test_a_refresh_of_another_process_is_not_run_again(scene: _Scene, stale: Stale) -> None:
    await scene.set(stale)
    await scene.backend.set(_LOCK, b"another process")

    answered = await scene.get_user()
    await scene.cache.close()

    assert answered == 1
    assert scene.user.loads == 0


async def test_a_background_refresh_is_not_run_without_its_lock(scene: _Scene) -> None:
    await scene.set(_IN_BACKGROUND)
    assert isinstance(scene.backend, _NoLocks)
    scene.backend.down = True

    answered = await scene.get_user()
    await scene.cache.close()

    assert answered == 1
    assert scene.user.loads == 0
    assert scene.failed == [Operation.REFRESH_LOCK]


async def test_a_load_a_call_waits_for_runs_without_its_lock(scene: _Scene) -> None:
    await scene.set(_PROMPT)
    assert isinstance(scene.backend, _NoLocks)
    scene.backend.down = True

    answered = await scene.get_user()

    assert answered == 2
    assert scene.status is CacheStatus.MISS
    assert scene.failed == [Operation.REFRESH_LOCK]


async def test_a_closed_cache_refuses_its_calls_and_holds_no_lock(scene: _Scene) -> None:
    await scene.set(_IN_BACKGROUND)
    await scene.cache.close()

    with pytest.raises(ClosedError):
        await scene.get_user()

    assert scene.user.loads == 0
    assert await scene.backend.get(_LOCK) is None


async def test_a_load_within_slow_after_answers(scene: _Scene) -> None:
    await scene.set(_PROMPT)

    answered = await scene.get_user()

    assert answered == 2
    assert scene.status is CacheStatus.MISS


async def test_a_load_past_slow_after_is_kept_for_the_calls_after_it(scene: _Scene) -> None:
    await scene.set(_IF_SLOW)
    scene.user.delay = 0.3

    answered = await scene.get_user()
    status = scene.status
    await asettled(scene.cache)

    assert (answered, status) == (1, CacheStatus.STALE_IF_SLOW)
    assert await scene.get_user() == 2
    assert scene.user.loads == 1


async def test_the_hooks_hear_of_a_load_that_failed_past_slow_after(scene: _Scene) -> None:
    await scene.set(_IF_SLOW)
    scene.user.delay = 0.3
    scene.user.error = RuntimeError("down")

    answered = await scene.get_user()
    await scene.cache.close()

    assert answered == 1
    assert scene.failed == [Operation.REFRESH]


async def test_a_load_that_failed_within_slow_after_raises_into_the_call_alone(scene: _Scene) -> None:
    await scene.set(_PROMPT)
    scene.user.error = RuntimeError("down")

    with pytest.raises(RuntimeError, match="down"):
        await scene.get_user()
    await scene.cache.close()

    assert scene.failed == []


async def test_the_hooks_hear_of_a_background_refresh_that_failed(scene: _Scene) -> None:
    await scene.set(_IN_BACKGROUND)
    scene.user.error = RuntimeError("down")

    answered = await scene.get_user()
    await scene.cache.close()

    assert answered == 1
    assert scene.failed == [Operation.REFRESH]


class _NoLocks(AsyncMemoryBackend):
    """A memory backend that takes no lock of a refresh while down."""

    down = False

    @override
    async def add(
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
        return await super().add(key, value, ttl=ttl)


class _User:
    """A source whose version, delay and error a test changes between its calls."""

    def __init__(self) -> None:
        self.version = 1
        self.delay = 0.0
        self.error: Exception | None = None
        self.loads = 0

    async def load(self) -> int:
        await asyncio.sleep(self.delay)
        self.loads += 1
        if self.error is not None:
            raise self.error
        return self.version


class _Scene:
    """A result of version 1 that is stale now, over a source at version 2."""

    def __init__(self, clock: Clock) -> None:
        self.clock = clock
        self.user = _User()
        self.hook = RecordingHook()
        self.backend = _NoLocks()
        self.cache = AsyncCache(self.backend, clock=clock, hooks=[self.hook])
        self.get_user: Any = None

    @property
    def status(self) -> CacheStatus:
        return self.hook.statuses[-1]

    @property
    def failed(self) -> list[Operation]:
        return [event.operation for event in self.hook.errors]

    async def set(self, stale: Stale) -> None:
        self.get_user = self.cache(ttl=60, key="user", stale=stale)(self.user.load)
        await self.get_user()
        self.clock.now += 61
        self.user.version = 2
        self.user.loads = 0

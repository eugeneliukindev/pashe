"""The refreshes apart from the call they answer, as asyncio runs them: a call cancelled while it waits."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from pashe.hooks import Operation
from tests.unit.cache.test_background_refresh_async import _PROMPT, _Scene

if TYPE_CHECKING:
    from tests.harness.helpers import Clock


@pytest.fixture
def scene(clock: Clock) -> _Scene:
    return _Scene(clock)


async def test_the_hooks_hear_of_a_load_that_failed_after_its_call_was_cancelled(scene: _Scene) -> None:
    await scene.set(_PROMPT)
    scene.user.delay = 0.1
    scene.user.error = RuntimeError("down")

    waiting = asyncio.ensure_future(scene.get_user())
    await asyncio.sleep(0.02)
    waiting.cancel()
    await asyncio.wait([waiting])
    await scene.cache.close()

    assert waiting.cancelled()
    assert scene.failed == [Operation.REFRESH]

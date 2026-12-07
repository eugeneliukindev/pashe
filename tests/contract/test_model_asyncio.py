"""Random runs of calls on an async backend agree with the model of the contract, from a thread of their own."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any

from hypothesis.stateful import run_state_machine_as_test

from tests.contract.model import CHECKS, model_of

if TYPE_CHECKING:
    from collections.abc import Callable

    from pashe.backends import AsyncBackend, Backend


async def test_a_backend_keeps_its_contract_in_any_order_of_calls(async_backend: AsyncBackend) -> None:
    driven: Any = _Blocking(async_backend, asyncio.get_running_loop())
    backend: Backend = driven  # every method of Backend, made of the async one

    await asyncio.to_thread(run_state_machine_as_test, model_of(backend), settings=CHECKS)


class _Blocking:
    """The async backend as a sync one: each call runs on the loop of the test, which the thread waits for."""

    __slots__ = ("_backend", "_loop")

    def __init__(self, backend: AsyncBackend, loop: asyncio.AbstractEventLoop) -> None:
        self._backend = backend
        self._loop = loop

    def __getattr__(self, name: str) -> Callable[..., Any]:
        method = getattr(self._backend, name)

        def blocking(*args: object, **kwargs: object) -> object:
            return asyncio.run_coroutine_threadsafe(method(*args, **kwargs), self._loop).result()

        return blocking

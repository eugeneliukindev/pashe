from __future__ import annotations

import asyncio
import contextlib
from typing import TYPE_CHECKING, final

from pashe._internal.retries import Retries

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Awaitable, Callable

    from pashe._internal.async_.backends.near.bus import AsyncInvalidationBus
    from pashe.options import Invalidation


@final
class AsyncFollower:
    """Hands the keys a bus hears to on_keys in a task of its own, until stopped.

    A failure of the bus, or of on_keys, goes to on_failure; after it, the follower
    subscribes again, ever less often while it keeps failing. A stream that ends has nothing more to tell, and the task ends with it.
    """

    __slots__ = ("_invalidation", "_on_failure", "_on_keys", "_task")

    def __init__(
        self,
        invalidation: Invalidation[AsyncInvalidationBus],
        on_keys: Callable[[list[str] | None], Awaitable[None]],
        on_failure: Callable[[Exception], Awaitable[None]],
    ) -> None:
        self._invalidation = invalidation
        self._on_keys = on_keys
        self._on_failure = on_failure
        self._task: asyncio.Task[None] | None = None

    def start(self) -> None:
        """Start following; it runs in a task of the running loop, over a stream opened here.

        Opening is cheap, as for a generator, and it comes before start returns, so what the
        stream registers on opening, such as a subscription of a bus in memory, is there at once.
        """
        self._task = asyncio.create_task(self._follow(self._invalidation.bus.subscribe()))

    async def stop(self) -> None:
        """Stop following and close the stream; a follower not started has nothing to stop.

        Raises:
            Exception: on_failure itself failed, which ended the task: nobody else heard of it.
        """
        if self._task is None:
            return
        self._task.cancel()
        await asyncio.wait({self._task})
        failure = None if self._task.cancelled() else self._task.exception()
        if failure is not None:
            raise failure

    async def _follow(self, stream: AsyncGenerator[list[str] | None] | None) -> None:
        """None: open the stream again first."""
        retries = Retries(self._invalidation.resubscribe)
        while True:
            try:  # noqa: WPS229 - opening a stream fails as reading it does: both open it again
                if stream is None:
                    stream = self._invalidation.bus.subscribe()
                async with contextlib.aclosing(stream) as opened:
                    async for keys in opened:
                        await self._on_keys(keys)
                return  # noqa: TRY300 - after the stream, not a part of what may fail
            except Exception as error:  # noqa: BLE001 - a task has no caller: on_failure tells it
                stream = None
                await self._on_failure(error)
                await asyncio.sleep(retries.next_delay())

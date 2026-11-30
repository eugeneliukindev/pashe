from __future__ import annotations

import asyncio
import contextlib
from typing import TYPE_CHECKING, final

from pashe._internal.backoff import Backoff, Retries

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Awaitable, Callable


@final
class AsyncFollower[T]:
    """Hands every item of a stream to on_item in a task of its own, until stopped.

    A failure of on_item, or of the stream, goes to on_failure; after one of the stream, it opens
    the stream again. A stream that ends has nothing more to tell, and the task ends with it.
    """

    __slots__ = ("_on_failure", "_on_item", "_open_stream", "_task")

    def __init__(
        self,
        open_stream: Callable[[], AsyncGenerator[T]],
        on_item: Callable[[T], Awaitable[None]],
        on_failure: Callable[[Exception], Awaitable[None]],
    ) -> None:
        self._open_stream = open_stream
        self._on_item = on_item
        self._on_failure = on_failure
        self._task: asyncio.Task[None] | None = None

    def start(self) -> None:
        """Start following; it runs in a task of the running loop, over a stream opened here.

        Opening is cheap, as for a generator, and it comes before start returns, so what the
        stream registers on opening, such as a subscription of a bus in memory, is there at once.
        """
        self._task = asyncio.create_task(self._follow(self._open_stream()))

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

    async def _follow(self, stream: AsyncGenerator[T] | None) -> None:
        """None: open the stream again first."""
        restarts = Retries(Backoff())
        while True:
            try:  # noqa: WPS229 - opening a stream fails as reading it does: both open it again
                if stream is None:
                    stream = self._open_stream()
                async with contextlib.aclosing(stream) as opened:
                    async for item in opened:
                        try:  # noqa: WPS505 - a failure of on_item goes to on_failure, and the stream goes on
                            await self._on_item(item)
                        except Exception as error:  # noqa: BLE001 - a task has no caller: on_failure tells it
                            await self._on_failure(error)
                return  # noqa: TRY300 - after the stream, not a part of what may fail
            except Exception as error:  # noqa: BLE001 - as above; the stream opens again
                stream = None
                await self._on_failure(error)
                await asyncio.sleep(restarts.next_delay())

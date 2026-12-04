from __future__ import annotations

import asyncio
import contextlib
import os
from typing import TYPE_CHECKING, final

from pashe._internal.backoff import Delays

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Awaitable, Callable

    from pashe._internal.backoff import Backoff
    from pashe._internal.buses.bus_async import AsyncInvalidationBus
    from pashe._internal.buses.messages import Changes


@final
class AsyncSubscription:
    """Hands the keys a bus receives to on_received in a task of its own, until stopped.

    It is of the process and the loop it was started in. A failure of the bus, or of on_received, goes to
    on_failure; after it, it subscribes again, ever less often while it keeps failing. A stream that
    ends has nothing more to tell, and the task ends with it.
    """

    __slots__ = ("_answered", "_bus", "_loop", "_on_failure", "_on_received", "_pid", "_resubscribe", "_task")

    def __init__(
        self,
        bus: AsyncInvalidationBus,
        on_received: Callable[[Changes], Awaitable[None]],
        on_failure: Callable[[Exception], Awaitable[None]],
        *,
        resubscribe: Backoff,
    ) -> None:
        self._bus = bus
        self._on_received = on_received
        self._on_failure = on_failure
        self._resubscribe = resubscribe

        self._loop: asyncio.AbstractEventLoop | None = None
        self._pid = os.getpid()
        self._task: asyncio.Task[None] | None = None
        self._answered = asyncio.Event()

    @property
    def here(self) -> bool:
        """Whether it runs in this loop; a bus that has nothing more to tell ended it."""
        return (
            self._loop is asyncio.get_running_loop()
            and self._pid == os.getpid()
            and self._task is not None
            and not self._task.done()
        )

    @property
    def gone(self) -> bool:
        """Whether what ran it is no more: another process, or a loop that ended."""
        return self._pid != os.getpid() or self._loop is None or self._loop.is_closed()

    def start(self) -> None:
        """Subscribe; it runs in a task of the running loop, over a stream opened here.

        Opening is cheap, as for a generator, and it comes before start returns, so what the
        stream registers on opening, such as a subscription of a bus in memory, is there at once.
        """
        self._loop = asyncio.get_running_loop()
        self._task = asyncio.create_task(self._receive(self._bus.subscribe()))

    async def answered(self) -> None:
        """Wait until the bus yields its first item, fails, or ends."""
        await self._answered.wait()

    async def stop(self) -> None:
        """Unsubscribe and close the stream; a subscription not started has nothing to stop.

        Raises:
            Exception: on_failure itself failed, which ended the task: nobody else heard of it.
        """
        if self._task is None or self.gone:
            return

        # of a loop that runs in another thread: nobody here can wait for it
        if self._loop is not None and self._loop is not asyncio.get_running_loop():
            self._loop.call_soon_threadsafe(self._task.cancel)
            return

        self._task.cancel()
        await asyncio.wait({self._task})

        failure = None if self._task.cancelled() else self._task.exception()
        if failure is not None:
            raise failure

    async def _receive(self, stream: AsyncGenerator[Changes] | None) -> None:
        """None: open the stream again first."""
        delays = Delays(self._resubscribe)
        while True:
            try:  # noqa: WPS229 - opening a stream fails as reading it does: both open it again
                if stream is None:
                    stream = self._bus.subscribe()
                async with contextlib.aclosing(stream) as opened:
                    async for keys in opened:
                        await self._on_received(keys)
                        self._answered.set()
                self._answered.set()
                return  # noqa: TRY300 - after the stream, not a part of what may fail
            except Exception as error:  # noqa: BLE001 - a task has no caller: on_failure tells it
                stream = None
                await self._on_failure(error)
                self._answered.set()
                await asyncio.sleep(delays.next_delay())

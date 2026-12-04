from __future__ import annotations

import contextlib
import os
import threading
from typing import TYPE_CHECKING, final

from pashe._internal.backoff import Delays

if TYPE_CHECKING:
    from collections.abc import Callable, Generator

    from pashe._internal.backoff import Backoff
    from pashe._internal.buses.bus_sync import InvalidationBus
    from pashe._internal.buses.messages import Changes


@final
class Subscription:
    """Hands the keys a bus receives to on_received in a thread of its own, until stopped.

    It is of the process it was started in. A failure of the bus, or of on_received, goes to on_failure; after
    it, it subscribes again, ever less often while it keeps failing. A stream that ends has nothing more to
    tell, and the thread ends with it. The thread checks whether it is stopped between items, so
    stop waits as long as the stream takes to yield one: an InvalidationBus yields at least once a second.
    """

    __slots__ = (
        "_answered",
        "_bus",
        "_failure",
        "_on_failure",
        "_on_received",
        "_pid",
        "_resubscribe",
        "_stopped",
        "_thread",
    )

    def __init__(
        self,
        bus: InvalidationBus,
        on_received: Callable[[Changes], None],
        on_failure: Callable[[Exception], None],
        *,
        resubscribe: Backoff,
    ) -> None:
        self._bus = bus
        self._on_received = on_received
        self._on_failure = on_failure
        self._resubscribe = resubscribe

        self._pid = os.getpid()
        self._stopped = threading.Event()
        self._thread: threading.Thread | None = None
        self._failure: Exception | None = None
        self._answered = threading.Event()

    @property
    def here(self) -> bool:
        """Whether its thread runs in this process; a bus that has nothing more to tell ended it."""
        return self._pid == os.getpid() and self._thread is not None and self._thread.is_alive()

    @property
    def gone(self) -> bool:
        """Whether what ran it is no more: it was started in another process, which forked this one."""
        return self._pid != os.getpid()

    def start(self) -> None:
        """Subscribe; it runs in a daemon thread, over a stream opened here.

        Opening is cheap, as for a generator, and it comes before start returns, so what the
        stream registers on opening, such as a subscription of a bus in memory, is there at once.
        """
        stream = self._bus.subscribe()
        self._thread = threading.Thread(
            target=self._receive_reporting, args=(stream,), name="pashe-subscription", daemon=True
        )
        self._thread.start()

    def answered(self) -> None:
        """Wait until the bus yields its first item, fails, or ends."""
        self._answered.wait()

    def stop(self) -> None:
        """Unsubscribe and close the stream; a subscription not started has nothing to stop.

        Raises:
            Exception: on_failure itself failed, which ended the thread: nobody else heard of it.
        """
        if self.gone:
            return

        self._stopped.set()
        if self._thread is not None:
            self._thread.join()

        if self._failure is not None:
            raise self._failure

    def _receive_reporting(self, stream: Generator[Changes] | None) -> None:
        try:
            self._receive(stream)
        except Exception as error:  # noqa: BLE001 - not dropped: stop raises it, as on the async side
            self._failure = error

    def _receive(self, stream: Generator[Changes] | None) -> None:
        """None: open the stream again first."""
        delays = Delays(self._resubscribe)
        while not self._stopped.is_set():
            try:  # noqa: WPS229 - opening a stream fails as reading it does: both open it again
                if stream is None:
                    stream = self._bus.subscribe()
                with contextlib.closing(stream) as opened:
                    for keys in opened:
                        if self._stopped.is_set():
                            return
                        self._on_received(keys)
                        self._answered.set()
                self._answered.set()
                return  # noqa: TRY300 - after the stream, not a part of what may fail
            except Exception as error:  # noqa: BLE001 - a thread has no caller: on_failure tells it
                stream = None
                self._on_failure(error)
                self._answered.set()
                self._stopped.wait(delays.next_delay())

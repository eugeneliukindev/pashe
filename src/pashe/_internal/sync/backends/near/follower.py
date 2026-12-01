from __future__ import annotations

import contextlib
import threading
from typing import TYPE_CHECKING, final

from pashe._internal.retries import Retries

if TYPE_CHECKING:
    from collections.abc import Callable, Generator

    from pashe._internal.sync.backends.near.bus import InvalidationBus
    from pashe.options import Invalidation


@final
class Follower:
    """Hands the keys a bus hears to on_keys in a thread of its own, until stopped.

    A failure of the bus, or of on_keys, goes to on_failure; after it, the follower
    subscribes again, ever less often while it keeps failing. A stream that ends has nothing more to
    tell, and the thread ends with it. The thread checks whether it is stopped between items, so
    stop waits as long as the stream takes to yield one: an InvalidationBus yields at least once a second.
    """

    __slots__ = ("_failure", "_invalidation", "_on_failure", "_on_keys", "_stopped", "_thread")

    def __init__(
        self,
        invalidation: Invalidation[InvalidationBus],
        on_keys: Callable[[list[str] | None], None],
        on_failure: Callable[[Exception], None],
    ) -> None:
        self._invalidation = invalidation
        self._on_keys = on_keys
        self._on_failure = on_failure
        self._stopped = threading.Event()
        self._thread: threading.Thread | None = None
        self._failure: Exception | None = None

    def start(self) -> None:
        """Start following; it runs in a daemon thread, over a stream opened here.

        Opening is cheap, as for a generator, and it comes before start returns, so what the
        stream registers on opening, such as a subscription of a bus in memory, is there at once.
        """
        stream = self._invalidation.bus.subscribe()
        self._thread = threading.Thread(
            target=self._follow_reporting, args=(stream,), name="pashe-follower", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        """Stop following and close the stream; a follower not started has nothing to stop.

        Raises:
            Exception: on_failure itself failed, which ended the thread: nobody else heard of it.
        """
        self._stopped.set()
        if self._thread is not None:
            self._thread.join()
        if self._failure is not None:
            raise self._failure

    def _follow_reporting(self, stream: Generator[list[str] | None] | None) -> None:
        try:
            self._follow(stream)
        except Exception as error:  # noqa: BLE001 - not dropped: stop raises it, as the async follower does
            self._failure = error

    def _follow(self, stream: Generator[list[str] | None] | None) -> None:
        """None: open the stream again first."""
        retries = Retries(self._invalidation.resubscribe)
        while not self._stopped.is_set():
            try:  # noqa: WPS229 - opening a stream fails as reading it does: both open it again
                if stream is None:
                    stream = self._invalidation.bus.subscribe()
                with contextlib.closing(stream) as opened:
                    for keys in opened:
                        if self._stopped.is_set():
                            return
                        self._on_keys(keys)
                return  # noqa: TRY300 - after the stream, not a part of what may fail
            except Exception as error:  # noqa: BLE001 - a thread has no caller: on_failure tells it
                stream = None
                self._on_failure(error)
                self._stopped.wait(retries.next_delay())

from __future__ import annotations

import contextlib
import threading
from typing import TYPE_CHECKING, final

from pashe._internal.backoff import Backoff, Retries

if TYPE_CHECKING:
    from collections.abc import Callable, Generator


@final
class Follower[T]:
    """Hands every item of a stream to on_item in a thread of its own, until stopped.

    A failure of on_item, or of the stream, goes to on_failure; after one of the stream, it opens
    the stream again, ever less often while it keeps failing. A stream that ends has nothing more to
    tell, and the thread ends with it. The thread checks whether it is stopped between items, so
    stop waits as long as the stream takes to yield one: an InvalidationBus yields at least once a second.
    """

    __slots__ = ("_failure", "_on_failure", "_on_item", "_open_stream", "_stopped", "_thread")

    def __init__(
        self,
        open_stream: Callable[[], Generator[T]],
        on_item: Callable[[T], None],
        on_failure: Callable[[Exception], None],
    ) -> None:
        self._open_stream = open_stream
        self._on_item = on_item
        self._on_failure = on_failure
        self._stopped = threading.Event()
        self._thread: threading.Thread | None = None
        self._failure: Exception | None = None

    def start(self) -> None:
        """Start following; it runs in a daemon thread, over a stream opened here.

        Opening is cheap, as for a generator, and it comes before start returns, so what the
        stream registers on opening, such as a subscription of a bus in memory, is there at once.
        """
        stream = self._open_stream()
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

    def _follow_reporting(self, stream: Generator[T] | None) -> None:
        try:
            self._follow(stream)
        except Exception as error:  # noqa: BLE001 - not dropped: stop raises it, as the async follower does
            self._failure = error

    def _follow(self, stream: Generator[T] | None) -> None:
        """None: open the stream again first."""
        restarts = Retries(Backoff())
        while not self._stopped.is_set():
            try:  # noqa: WPS229 - opening a stream fails as reading it does: both open it again
                if stream is None:
                    stream = self._open_stream()
                with contextlib.closing(stream) as opened:
                    for item in opened:
                        if self._stopped.is_set():
                            return
                        try:  # noqa: WPS505 - a failure of on_item goes to on_failure, and the stream goes on
                            self._on_item(item)
                        except Exception as error:  # noqa: BLE001 - a thread has no caller: on_failure tells it
                            self._on_failure(error)
                return  # noqa: TRY300 - after the stream, not a part of what may fail
            except Exception as error:  # noqa: BLE001 - as above; the stream opens again
                stream = None
                self._on_failure(error)
                self._stopped.wait(restarts.next_delay())

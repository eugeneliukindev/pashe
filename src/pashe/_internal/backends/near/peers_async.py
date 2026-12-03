from __future__ import annotations

import threading
from typing import TYPE_CHECKING, final

from pashe._internal.backends.near.subscription_async import AsyncSubscription
from pashe.errors import BackendError
from pashe.hooks import ErrorEvent, Operation

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Sequence

    from pashe._internal.backoff import Backoff
    from pashe._internal.buses.bus_async import AsyncInvalidationBus
    from pashe._internal.hooks import Hooks


@final
class AsyncPeers:
    # The other near caches over the same shared backend: tells them what changed here, and receives what changed
    # there. The subscription is of one process, and of one loop: in another it starts anew.
    __slots__ = (
        "_bus",
        "_closed",
        "_hooks",
        "_lock",
        "_missed",
        "_on_changed",
        "_resubscribe",
        "_subscribed",
        "_subscription",
    )

    def __init__(
        self,
        bus: AsyncInvalidationBus,
        on_changed: Callable[[Sequence[str] | None], Awaitable[None]],
        hooks: Hooks,
        *,
        resubscribe: Backoff,
    ) -> None:
        """``on_changed``: takes the keys that changed there; None for every key, as each subscription begins."""
        self._bus = bus
        self._on_changed = on_changed
        self._hooks = hooks
        self._resubscribe = resubscribe

        # shortcut: a fork while another thread holds it leaves the child unsubscribed, with no copies; a lock of
        # the process if that is ever met
        self._lock = threading.Lock()
        self._subscription: AsyncSubscription | None = None
        self._subscribed = False
        self._missed = False
        self._closed = False

    def receives_every_change(self) -> bool:
        """Subscribe when nothing does; whether every change is received here and now."""
        subscription = self._subscription
        # first, as almost every read ends here
        if subscription is not None and subscription.here:
            return self._subscribed
        if subscription is None or subscription.gone:
            self._subscribe(subscription)
        return False

    async def open(self) -> None:
        """Subscribe, unless it is subscribed already, and wait until the bus answers or fails."""
        self.receives_every_change()

        subscription = self._subscription
        if subscription is not None and subscription.here:
            await subscription.answered()

    async def publish(self, keys: Sequence[str] | None) -> None:
        """Tell the others which keys changed here; None for every key, so they drop every copy."""
        try:
            # messages that did not reach them: they drop every copy, as after a lost connection
            if self._missed:
                await self._bus.publish(None)
                self._missed = False
            await self._bus.publish(keys)
        except BackendError as error:
            # until a publish goes through, the others keep their copies up to their TTL
            self._missed = True
            self._hooks.on_error(
                ErrorEvent(Operation.PUBLISH, keys[0] if keys is not None and len(keys) == 1 else "", error)
            )

    async def close(self) -> None:
        with self._lock:
            # a call after it subscribes to nothing, which no one would stop
            self._closed = True
            subscription = self._subscription
            self._subscription = None

        if subscription is not None:
            await subscription.stop()

    def _subscribe(self, gone: AsyncSubscription | None) -> None:
        # another thread subscribes already: nobody waits for it
        if not self._lock.acquire(blocking=False):
            return
        try:  # noqa: WPS229 - whatever fails, the lock is released
            if self._closed or self._subscription is not gone:
                return

            subscription = AsyncSubscription(
                self._bus, self._on_received, self._on_failure, resubscribe=self._resubscribe
            )
            self._subscribed = False
            subscription.start()
            self._subscription = subscription
        finally:
            self._lock.release()

    async def _on_received(self, keys: Sequence[str] | None) -> None:
        if keys is None:
            await self._on_changed(None)
            # after it, and not on an empty list, which a bus may yield before it is subscribed
            self._subscribed = True
        elif keys:
            await self._on_changed(keys)

    async def _on_failure(self, error: Exception) -> None:
        self._subscribed = False
        self._hooks.on_error(ErrorEvent(Operation.SUBSCRIBE, "", error))


@final
class AsyncNoOpPeers:
    # What a near cache has unless it is given a bus: no peers to hear of, so every copy lives out its TTL.
    __slots__ = ()

    def receives_every_change(self) -> bool:
        return True

    async def open(self) -> None:
        """Subscribe to nothing."""

    async def publish(self, keys: Sequence[str] | None) -> None:
        """Tell nobody."""

    async def close(self) -> None:
        """Close nothing."""

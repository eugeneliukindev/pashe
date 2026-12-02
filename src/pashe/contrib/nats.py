"""NATS through nats-py: a bus for near caches, for async code; the nats extra."""

from __future__ import annotations

import contextlib
from typing import TYPE_CHECKING, Final, final, override

from pashe._internal.async_.backends.near.bus import AsyncInvalidationBus
from pashe._internal.breakers import Breaker, NoOpBreaker
from pashe._internal.bus_messages import IDLE_SECONDS, decode_message, encode_messages
from pashe._internal.checks import validate_type
from pashe.errors import BackendError, InvalidOptionsError, MissingExtraError

try:
    from nats import errors
    from nats.aio.client import Client
except ModuleNotFoundError as error:
    raise MissingExtraError(__name__, "nats", name=error.name) from error

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Generator, Sequence

__all__ = ["AsyncNATSBus"]

# what a wait may fix; the rest, such as a refused login or a bad subject, goes up as it is
_OUTAGES: Final = (
    errors.ConnectionClosedError,
    errors.ConnectionDrainingError,
    errors.ConnectionReconnectingError,
    errors.NoServersError,
    errors.OutboundBufferLimitError,
    errors.StaleConnectionError,
    errors.TimeoutError,
    OSError,
)
_WILDCARDS: Final = frozenset("*> ")  # with one a subject is many, and a message goes to one


@final
class AsyncNATSBus(AsyncInvalidationBus):
    """A near cache bus over core NATS: every near cache on the subject hears every change.

    The client reconnects on its own. A message is lost while it is disconnected, so the near cache
    drops all its copies then, and once it is connected again.

    Examples:
        >>> import nats
        >>> from pashe.backends import AsyncMemoryBackend, AsyncNearCacheBackend
        >>> from pashe.options import Invalidation
        >>> from pashe.contrib.nats import AsyncNATSBus
        >>> async def connect(shared) -> AsyncNearCacheBackend:
        ...     client = await nats.connect("nats://localhost:4222")
        ...     return AsyncNearCacheBackend(
        ...         AsyncMemoryBackend(max_entries=1000), shared, invalidation=Invalidation(AsyncNATSBus(client))
        ...     )
    """

    __slots__ = ("_breaker", "_client", "_subject")

    def __init__(
        self,
        client: Client,
        /,
        *,
        subject: str = "pashe.invalidation",
        breaker: Breaker | None = None,
    ) -> None:
        """Create a bus over client, which it does not close.

        Args:
            client: a connected client of nats-py.
            subject: the subject of the messages; the near caches over the same backend use the same one.
            breaker: decides whether a message may be sent; NoOpBreaker, which always lets it, by default.

        Raises:
            TypeError: an argument is not of the type its annotation names.
            InvalidOptionsError: subject is empty, or has a wildcard or a space.
        """
        validate_type("client", client, Client)
        validate_type("subject", subject, str)
        validate_type("breaker", breaker, Breaker | None)
        if not subject or _WILDCARDS.intersection(subject):
            msg = f"subject is {subject!r}: one subject, with no wildcard and no space, such as pashe.invalidation"
            raise InvalidOptionsError(msg)

        self._client = client
        self._subject = subject
        self._breaker = NoOpBreaker() if breaker is None else breaker

    @override
    async def publish(self, keys: Sequence[str] | None, /) -> None:
        with self._breaker.guarding(), _translated_errors():
            # a client that is down keeps messages for when it is up again: the near cache has to know now
            if not self._client.is_connected:
                raise errors.ConnectionClosedError
            for message in encode_messages(keys, max_bytes=self._client.max_payload):
                await self._client.publish(self._subject, message.encode())  # noqa: WPS476 - in the order of the keys

    @override
    async def subscribe(self) -> AsyncGenerator[list[str] | None]:  # noqa: WPS231 - one session, read top down
        with _translated_errors():
            subscription = await self._client.subscribe(self._subject)  # pyright: ignore[reportUnknownMemberType] - typed in part
            try:  # noqa: WPS229 - whatever of subscribing fails, the subscription ends
                # the server may read the subscription after a message of another connection
                await self._client.flush()
                reconnects = self._client.stats["reconnects"]
                yield None
                while True:  # noqa: WPS457 - a stream of changes never ends; closing it ends the subscription
                    message = None
                    with contextlib.suppress(errors.TimeoutError):  # nothing changed
                        message = await subscription.next_msg(timeout=IDLE_SECONDS)  # noqa: WPS220 - as above
                    # before the message: what was lost came before it
                    if self._client.stats["reconnects"] != reconnects or not self._client.is_connected:
                        raise errors.StaleConnectionError  # noqa: WPS220 - as above
                    yield [] if message is None else decode_message(message.data)
            finally:
                with contextlib.suppress(errors.Error):  # the client is closed, and the subscription with it
                    await subscription.unsubscribe()


@contextlib.contextmanager
def _translated_errors() -> Generator[None]:
    """The errors of nats-py raised as those of pashe; an async call awaits in it."""
    try:
        yield
    except _OUTAGES as error:
        msg = f"nats: {error}"
        raise BackendError(msg) from error

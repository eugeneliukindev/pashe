from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Sequence


class AsyncInvalidationBus(ABC):
    """Carries "these keys changed" between near caches; only key names travel.

    Examples:
        A bus of your own implements publish and subscribe; this one records what a near cache
        publishes, for a test. A memory backend stands in for Redis, so the near cache warns with
        OneProcessWarning.

        >>> from pashe.backends import AsyncMemoryBackend, AsyncNearCacheBackend
        >>> from pashe._internal.buses.invalidation import Invalidation
        >>> from pashe.buses import AsyncInvalidationBus
        >>> class RecordingBus(AsyncInvalidationBus):
        ...     def __init__(self):
        ...         self.published = []
        ...
        ...     async def publish(self, keys, /):
        ...         self.published.append(keys)
        ...
        ...     async def subscribe(self):
        ...         yield None  # the messages of before are not heard: every copy goes
        >>> bus = RecordingBus()
        >>> near = AsyncNearCacheBackend(AsyncMemoryBackend(), AsyncMemoryBackend(), invalidation=Invalidation(bus))
        >>> await near.set("user:1", b"Ada")
        >>> bus.published
        [['user:1']]
        >>> await near.aclose()
    """

    __slots__ = ()

    @abstractmethod
    async def publish(self, keys: Sequence[str] | None, /) -> None:
        """Tell the near caches that keys changed, the near caches of other processes too.

        Anyone may publish, such as a worker that writes past its near cache or a script after a
        cleanup by hand; a key is named as it is stored in the shared backend, with the prefix of
        its cache.

        Args:
            keys: the keys that changed; None means every key.

        Raises:
            BackendError: the message could not be sent.
        """
        raise NotImplementedError

    @abstractmethod
    def subscribe(self) -> AsyncGenerator[list[str] | None]:
        """The keys others changed, as they come, until the near cache closes the generator.

        It yields None once it is subscribed, and whenever messages may have been lost since, so every copy
        goes. It need not reconnect: after a BackendError the near cache has no copies and subscribes
        again after a wait, as its Invalidation says. A generator that ends hears nothing
        more. On the sync side it yields at least once a second, an empty list when nothing changed, so
        the thread that reads it can stop.

        Raises:
            BackendError: the connection is lost.
        """
        raise NotImplementedError

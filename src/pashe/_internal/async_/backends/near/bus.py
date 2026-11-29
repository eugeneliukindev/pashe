from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, final, override

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Sequence


class AsyncInvalidationBus(ABC):
    """Carries "these keys changed" between near caches; only key names travel.

    Examples:
        A bus of your own implements publish and subscribe:

        >>> from pashe.invalidation import AsyncInvalidationBus
        >>> class Quiet(AsyncInvalidationBus):
        ...     async def publish(self, keys, /):
        ...         pass
        ...
        ...     async def subscribe(self):
        ...         yield None  # every copy goes: no message of before is heard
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

        It yields None whenever messages may have been lost, such as when it starts and after a
        reconnect, so every copy goes. It reconnects on its own; a generator that ends hears
        nothing more. On the sync side it yields at least once a second, an empty list when
        nothing changed, so the thread that reads it can stop.
        """
        raise NotImplementedError


@final
class AsyncNoOpBus(AsyncInvalidationBus):
    """Tells no one: what a near cache has unless it is given a bus.

    The copies of the other near caches then live out their local_ttl after a write.

    Examples:
        >>> from pashe.invalidation import AsyncNoOpBus
        >>> await AsyncNoOpBus().publish(["user:1"])
    """

    __slots__ = ()

    @override
    async def publish(self, keys: Sequence[str] | None, /) -> None:
        """Send nothing.

        Args:
            keys: the keys that changed; no one hears of them.
        """

    @override
    async def subscribe(self) -> AsyncGenerator[list[str] | None]:
        """Hear nothing: the generator ends at once.

        Yields:
            Nothing: no message ever comes.
        """
        nothing: tuple[list[str] | None, ...] = ()
        for keys in nothing:  # a generator that yields nothing
            yield keys

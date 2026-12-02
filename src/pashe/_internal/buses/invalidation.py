"""How a near cache hears of the keys other ones changed: over a bus, and how it comes back to one it lost."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, final

from pashe._internal.backoff import Backoff

if TYPE_CHECKING:
    from pashe.buses import AsyncInvalidationBus, InvalidationBus


@final
@dataclass(frozen=True, slots=True, init=False)
class Invalidation[B: InvalidationBus | AsyncInvalidationBus]:
    """How near caches tell each other which keys they changed: over a bus, and how it comes back to one it lost.

    Attributes:
        bus: carries the keys that changed, of the side of the near cache.
        resubscribe: how long the near cache waits before it subscribes again after it lost the bus.

    Examples:
        >>> from pashe.backends import MemoryBackend, NearCacheBackend
        >>> from pashe.contrib.redis import RedisBackend, RedisPubSubBus
        >>> from pashe.buses import Invalidation
        >>> from pashe.options import Backoff
        >>> from redis import Redis
        >>> client = Redis.from_url("redis://localhost:6379/0", socket_timeout=1)
        >>> near = NearCacheBackend(
        ...     MemoryBackend(max_entries=1000),
        ...     RedisBackend(client),
        ...     invalidation=Invalidation(RedisPubSubBus(client), resubscribe=Backoff(first=0.5, longest=10)),
        ... )
    """

    bus: B
    resubscribe: Backoff

    def __init__(self, bus: B, *, resubscribe: Backoff = Backoff()) -> None:  # noqa: WPS404 - frozen, safe to share
        """Check the options.

        Args:
            bus: carries the keys that changed.
            resubscribe: how long to wait; until it is subscribed again, the near cache has no copies and
                reads its shared backend.
        """
        object.__setattr__(self, "bus", bus)
        object.__setattr__(self, "resubscribe", resubscribe)

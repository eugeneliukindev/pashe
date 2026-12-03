"""Invalidation buses: tell the other near caches which keys changed.

A NearCacheBackend of pashe.backends takes one as its bus; only key names travel. Subclass
InvalidationBus, or AsyncInvalidationBus, for a transport of your own; pashe.contrib.redis
has one over Redis pub/sub. Publish on a bus yourself to drop the copies of keys written past every
near cache, such as by a worker that caches without one.
"""

from pashe._internal.buses.bus_async import AsyncInvalidationBus
from pashe._internal.buses.bus_sync import InvalidationBus

__all__ = [
    "AsyncInvalidationBus",
    "InvalidationBus",
]

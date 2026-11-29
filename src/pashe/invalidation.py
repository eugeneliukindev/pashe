"""Invalidation buses: tell the other near caches which keys changed.

A NearCacheBackend of pashe.backends takes one as ``bus``; only key names travel. Subclass
InvalidationBus, or AsyncInvalidationBus, for a transport of your own; pashe.contrib.redis
has one over Redis pub/sub. Publish on a bus yourself to drop the copies of keys written past every
near cache, such as by a worker that caches without one. Backoff says how long a bus waits before
it listens again after its transport failed.
"""

from pashe._internal.async_.backends.near.bus import AsyncInvalidationBus, AsyncNoOpBus
from pashe._internal.backoff import Backoff
from pashe._internal.sync.backends.near.bus import InvalidationBus, NoOpBus

__all__ = [
    "AsyncInvalidationBus",
    "AsyncNoOpBus",
    "Backoff",
    "InvalidationBus",
    "NoOpBus",
]

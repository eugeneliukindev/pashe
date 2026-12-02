"""Caching for Python services: stale results, stampede protection, tags, locks and rate limits.

The root holds what every user needs: the caches and the types of what they decorate, the locks
and the rate limiter. The rest lives in modules by topic: pashe.errors, pashe.limits,
pashe.locks, pashe.hooks, and the packages of backends, invalidation buses, codecs and compressors.
"""

from importlib.metadata import version

from pashe._internal.cache.answer import recorded_calls
from pashe._internal.cache.cache_async import AsyncCache
from pashe._internal.cache.cache_sync import Cache
from pashe._internal.cache.cached_async import AsyncCachedFunction
from pashe._internal.cache.cached_batch_async import AsyncCachedBatchFunction
from pashe._internal.cache.cached_batch_sync import CachedBatchFunction
from pashe._internal.cache.cached_sync import CachedFunction
from pashe._internal.cache.context import memo, no_cache
from pashe._internal.cache.values_async import AsyncValues
from pashe._internal.cache.values_sync import Values
from pashe._internal.limits.limiter_async import AsyncRateLimiter
from pashe._internal.limits.limiter_sync import RateLimiter
from pashe._internal.locks.locks_async import AsyncLocks
from pashe._internal.locks.locks_sync import Locks

__all__ = [
    "AsyncCache",
    "AsyncCachedBatchFunction",
    "AsyncCachedFunction",
    "AsyncLocks",
    "AsyncRateLimiter",
    "AsyncValues",
    "Cache",
    "CachedBatchFunction",
    "CachedFunction",
    "Locks",
    "RateLimiter",
    "Values",
    "memo",
    "no_cache",
    "recorded_calls",
]

__version__ = version("pashe")

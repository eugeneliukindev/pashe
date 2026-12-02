"""Places where entries live, and the base classes of your own.

The near cache puts a small cache in memory in front of a shared backend such as Redis:
hot keys are read from memory, and reads go on for a while when the shared backend is slow.
Writes and deletes go to the shared backend and drop the local copy; counters, locks and TTLs
always use the shared backend. A bus of pashe.buses tells the other near caches which keys
changed.

SQLiteBackend stores entries in a file: they outlive a restart, and every process on the machine
shares them, with no server. MemcachedBackend stores them in a memcached, which pashe speaks to
itself, with no extra.
"""

from pashe._internal.backends.backend_async import AsyncBackend, AsyncScanningBackend
from pashe._internal.backends.backend_sync import Backend, ScanningBackend
from pashe._internal.backends.memcached.backend_async import AsyncMemcachedBackend
from pashe._internal.backends.memcached.backend_sync import MemcachedBackend
from pashe._internal.backends.memory_async import AsyncMemoryBackend
from pashe._internal.backends.memory_sync import MemoryBackend
from pashe._internal.backends.near.backend_async import AsyncNearCacheBackend
from pashe._internal.backends.near.backend_sync import NearCacheBackend
from pashe._internal.backends.sqlite import AsyncSQLiteBackend, SQLiteBackend

__all__ = [
    "AsyncBackend",
    "AsyncMemcachedBackend",
    "AsyncMemoryBackend",
    "AsyncNearCacheBackend",
    "AsyncSQLiteBackend",
    "AsyncScanningBackend",
    "Backend",
    "MemcachedBackend",
    "MemoryBackend",
    "NearCacheBackend",
    "SQLiteBackend",
    "ScanningBackend",
]

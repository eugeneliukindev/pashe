from psycopg_pool import AsyncConnectionPool

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend, AsyncNearCacheBackend
from pashe.contrib.psycopg import AsyncPsycopgBackend, AsyncPsycopgBus
from pashe.buses import Invalidation

pool = AsyncConnectionPool(
    "postgresql://localhost/shop",
    open=False,
    timeout=1,
    kwargs={"autocommit": True, "options": "-c statement_timeout=1000"},
)
backend = AsyncNearCacheBackend(
    AsyncMemoryBackend(max_entries=1000),
    AsyncPsycopgBackend(pool),
    invalidation=Invalidation(AsyncPsycopgBus(pool)),
)
cache = AsyncCache(backend)

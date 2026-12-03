from psycopg_pool import AsyncConnectionPool

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend, AsyncNearCacheBackend
from pashe.contrib.psycopg import AsyncPsycopgBackend, AsyncPsycopgBus

pool = AsyncConnectionPool(
    "postgresql://localhost/shop",
    open=False,
    timeout=1,
    kwargs={"autocommit": True, "options": "-c statement_timeout=1000"},
)
backend = AsyncNearCacheBackend(
    AsyncMemoryBackend(max_entries=1000),
    AsyncPsycopgBackend(pool),
    bus=AsyncPsycopgBus(pool),
)
cache = AsyncCache(backend)

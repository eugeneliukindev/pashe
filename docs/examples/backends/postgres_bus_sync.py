from psycopg_pool import ConnectionPool

from pashe import Cache
from pashe.backends import MemoryBackend, NearCacheBackend
from pashe.contrib.psycopg import PsycopgBackend, PsycopgBus

pool = ConnectionPool(
    "postgresql://localhost/shop",
    open=False,
    timeout=1,
    kwargs={"autocommit": True, "options": "-c statement_timeout=1000"},
)
backend = NearCacheBackend(
    MemoryBackend(max_entries=1000),
    PsycopgBackend(pool),
    bus=PsycopgBus(pool),
)
cache = Cache(backend)

from psycopg_pool import ConnectionPool

from pashe import Cache
from pashe.backends import MemoryBackend, NearCacheBackend
from pashe.contrib.psycopg import PostgresBackend, PostgresBus
from pashe.options import Invalidation

pool = ConnectionPool(
    "postgresql://localhost/shop",
    open=False,
    timeout=1,
    kwargs={"autocommit": True, "options": "-c statement_timeout=1000"},
)
backend = NearCacheBackend(
    MemoryBackend(max_entries=1000),
    PostgresBackend(pool),
    invalidation=Invalidation(PostgresBus(pool)),
)
cache = Cache(backend)

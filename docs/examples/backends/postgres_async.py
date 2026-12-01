from psycopg_pool import AsyncConnectionPool

from pashe import AsyncCache
from pashe.contrib.psycopg import AsyncPostgresBackend

pool = AsyncConnectionPool(
    "postgresql://localhost/shop",
    open=False,
    timeout=1,
    kwargs={"autocommit": True, "options": "-c statement_timeout=1000"},
)
backend = AsyncPostgresBackend(pool)
cache = AsyncCache(backend)


async def start() -> None:  # when the application starts
    await pool.open()
    await backend.create_table()

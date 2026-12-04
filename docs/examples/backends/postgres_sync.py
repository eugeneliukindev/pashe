from psycopg_pool import ConnectionPool

from pashe import Cache
from pashe.contrib.psycopg import PsycopgBackend

pool = ConnectionPool(
    "postgresql://localhost/shop",
    open=False,
    timeout=1,
    kwargs={"autocommit": True, "options": "-c statement_timeout=1000"},
)
backend = PsycopgBackend(pool)
cache = Cache(backend)


def start() -> None:  # when the application starts
    pool.open()
    backend.create_table()

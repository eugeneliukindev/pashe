from psycopg_pool import ConnectionPool

from pashe.contrib.psycopg import PostgresBackend

pool = ConnectionPool("postgresql://localhost/shop", open=False)
backend = PostgresBackend(pool)


def start() -> None:  # when the application starts
    pool.open()
    backend.create_table()  # without it, the first call raises UndefinedTable

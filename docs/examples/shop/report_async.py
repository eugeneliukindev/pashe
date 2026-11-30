import tempfile
from datetime import timedelta
from pathlib import Path

from pashe import AsyncCache
from pashe.backends import AsyncSQLiteBackend
from pashe.options import Load, Stale, Stampede

backend = AsyncSQLiteBackend(Path(tempfile.gettempdir()) / "shop.db")  # every process of the machine
cache = AsyncCache(backend, prefix="shop:")


async def query_sales(day: str) -> tuple[int, int]:  # your database, for seconds
    return (2, 3280) if day == "2026-11-21" else (0, 0)


@cache(
    ttl=60,
    key="report:sales:{day}",
    stale=Stale(while_revalidate=timedelta(minutes=10)),  # the old report answers at once while a new one is built
    stampede=Stampede(lock_for=30),  # one process of the service builds it, the others wait for it
    load=Load(max_at_once=2),  # at most two reports build at once in a process
)
async def sales_report(day: str) -> dict[str, int]:
    orders, revenue_cents = await query_sales(day)
    return {"orders": orders, "revenue_cents": revenue_cents}


async def main() -> None:
    assert await sales_report("2026-11-21") == {"orders": 2, "revenue_cents": 3280}

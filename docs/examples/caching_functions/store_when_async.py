from datetime import timedelta

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.options import Store

cache = AsyncCache(AsyncMemoryBackend())


@cache(ttl=timedelta(hours=1), key="order:{order_id}", store=Store(when=lambda order: order["status"] == "done"))
async def get_order(order_id: int) -> dict[str, str]:
    return {"status": "done" if order_id == 1 else "pending"}


async def main() -> None:
    await get_order(1)  # done: stored, the next call is a hit
    await get_order(2)  # pending: answered, not stored, the next call refreshes
    assert await get_order.get(1) == {"status": "done"}
    assert await get_order.get(2) is None

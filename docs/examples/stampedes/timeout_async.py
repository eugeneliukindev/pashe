# --8<-- [start:show]
import asyncio
from typing import TypedDict

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.options import Load, Stale

cache = AsyncCache(AsyncMemoryBackend())


class Quote(TypedDict):
    symbol: str
    price_cents: int


@cache(ttl=60, stale=Stale(if_error=600), load=Load(max_at_once=10, timeout=2))
async def get_quote(symbol: str) -> Quote:
    await asyncio.sleep(0)  # your slow API: cancelled after 2 seconds
    return Quote(symbol=symbol, price_cents=19_000)


# --8<-- [end:show]
async def main() -> None:
    await get_quote("AAPL")

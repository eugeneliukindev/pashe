import asyncio

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.errors import LoadTimeoutError
from pashe.options import Load

cache = AsyncCache(AsyncMemoryBackend())


@cache(ttl=60, key="quote:{symbol}", load=Load(timeout=0.1))
async def get_quote(symbol: str) -> float:
    await asyncio.sleep(1)  # a source that hangs
    return 1.0


async def main() -> None:
    try:
        await get_quote("AAPL")
    except LoadTimeoutError as error:
        assert "ran past its timeout" in str(error)


if __name__ == "__main__":
    asyncio.run(main())

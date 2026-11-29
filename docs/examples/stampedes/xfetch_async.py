# --8<-- [start:show]
from typing import TypedDict

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.options import Stampede, XFetch

cache = AsyncCache(AsyncMemoryBackend())


class Prices(TypedDict):
    id: int


@cache(ttl=60, stampede=Stampede(revalidate_early=XFetch(beta=1)))
async def get_prices() -> Prices:
    return Prices(id=1)  # your slow query


# --8<-- [end:show]

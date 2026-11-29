# --8<-- [start:show]
import os
from typing import TypedDict

from redis.asyncio import Redis

from pashe import AsyncCache
from pashe.contrib.redis import AsyncRedisBackend
from pashe.options import Stampede

cache = AsyncCache(AsyncRedisBackend(Redis.from_url(os.environ["REDIS_URL"])))  # every process of every machine


class Report(TypedDict):
    id: int


@cache(ttl=60, stampede=Stampede(lock_for=5))  # one process loads, the others wait
async def get_report(report_id: int) -> Report:
    return Report(id=report_id)  # the slow query of yours


# --8<-- [end:show]
async def main() -> None:
    await get_report(1)

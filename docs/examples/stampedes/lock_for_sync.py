# --8<-- [start:show]
import os
from typing import TypedDict

from redis import Redis

from pashe import Cache
from pashe.contrib.redis import RedisBackend
from pashe.options import Stampede

cache = Cache(RedisBackend(Redis.from_url(os.environ["REDIS_URL"])))  # every process of every machine


class Report(TypedDict):
    id: int


@cache(ttl=60, stampede=Stampede(lock_for=5))  # one process loads, the others wait
def get_report(report_id: int) -> Report:
    return Report(id=report_id)  # the slow query of yours


# --8<-- [end:show]
def main() -> None:
    get_report(1)

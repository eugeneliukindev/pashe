import asyncio

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.options import Stampede

backend = AsyncMemoryBackend()  # shared by both processes below, as Redis would be
loads = 0


def cached(stampede: Stampede):  # the same code, run by each process
    @AsyncCache(backend)(ttl=60, key="report", stampede=stampede)
    async def build_report() -> str:
        global loads
        loads += 1
        await asyncio.sleep(0.2)  # the load takes 0.2 s
        return "report"

    return build_report

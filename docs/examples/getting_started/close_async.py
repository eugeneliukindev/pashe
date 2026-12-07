from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend

cache = AsyncCache(AsyncMemoryBackend())


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
    async with cache:  # opened in each worker as it starts, closed with its backend and fallback as it stops
        yield


app = FastAPI(lifespan=lifespan)


async def main() -> None:
    async with AsyncCache(AsyncMemoryBackend()) as script_cache:  # closed when the block ends, also when it raises
        await script_cache.ping()

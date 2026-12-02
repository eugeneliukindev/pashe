from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from pashe import Cache
from pashe.backends import MemoryBackend

cache = Cache(MemoryBackend())


def main() -> None:
    with Cache(MemoryBackend()) as script_cache:  # closed when the block ends, also when it raises
        script_cache.ping()


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
    with cache:  # opened in each worker as it starts, closed with its backend and fallback as it stops
        yield


app = FastAPI(lifespan=lifespan)

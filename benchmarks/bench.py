"""The benchmarks of pashe, with pyperf: the codecs, the compressors, a cached call, and the same call with cashews and aiocache.

``just bench`` runs them over a Redis of its own in Docker and writes benchmarks/results.json; ``report.py`` turns it
into the tables of the page Benchmarks. Each benchmark runs in processes of its own, as pyperf runs them, so one
process measures one thing: what a benchmark sets up is made on its first call.
"""

from __future__ import annotations

import asyncio
import itertools
import os
import urllib.parse
import uuid
from typing import TYPE_CHECKING, Final, TypedDict, cast, override

import pyperf
import redis
import redis.asyncio

from benchmarks.products import COUNTS, Product, product_dicts, products
from pashe import AsyncCache, Cache
from pashe.backends import AsyncMemoryBackend, MemoryBackend, SQLiteBackend
from pashe.codecs import Codec, JSONCodec, PickleCodec
from pashe.compressors import Compressor, GzipCompressor, NoOpCompressor
from pashe.contrib.lz4 import LZ4Compressor
from pashe.contrib.msgspec import MsgspecJSONCodec, MsgspecMsgpackCodec
from pashe.contrib.orjson import OrjsonCodec
from pashe.contrib.pydantic import PydanticCodec
from pashe.contrib.redis import AsyncRedisBackend, RedisBackend
from pashe.contrib.zstd import ZstdCompressor
from pashe.hooks import CallEvent, Hook

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

REDIS_URL: Final = os.environ.get("PASHE_BENCH_REDIS", "redis://localhost:6379/0")
ITEMS: Final = 100  # of a batch

# a codec, and whether it rebuilds the products or gives back dicts, as each codec does on a page
CODECS: Final[dict[str, tuple[Codec, bool]]] = {
    "JSONCodec": (JSONCodec(), False),
    "OrjsonCodec": (OrjsonCodec(), False),
    "MsgspecJSONCodec": (MsgspecJSONCodec(), True),
    "MsgspecMsgpackCodec": (MsgspecMsgpackCodec(), True),
    "PydanticCodec": (PydanticCodec(), True),
    "PickleCodec": (PickleCodec(secret="a secret of sixteen bytes or more"), True),
}
COMPRESSORS: Final[dict[str, Compressor]] = {
    "none": NoOpCompressor(),
    "ZstdCompressor(level=3)": ZstdCompressor(level=3),
    "LZ4Compressor()": LZ4Compressor(),
    "GzipCompressor(level=1)": GzipCompressor(level=1),
    "GzipCompressor(level=6)": GzipCompressor(level=6),
}


class User(TypedDict):
    id: int
    name: str


def value_of(codec: str, count: int) -> tuple[object, object]:
    """What the codec stores, and the type it decodes it as."""
    if CODECS[codec][1]:
        return products(count), list[Product]
    return product_dicts(count), list[dict[str, object]]


def compressor_input(count: int) -> bytes:
    """What a compressor gets: the bytes of a codec."""
    return MsgspecMsgpackCodec().encode(products(count))


def main() -> None:
    runner = pyperf.Runner()
    runner.metadata["redis"] = REDIS_URL

    for name, count in itertools.product(CODECS, COUNTS):
        codec = CODECS[name][0]
        value, form = value_of(name, count)
        runner.bench_func(f"codec {name} encode {count}", codec.encode, value)
        runner.bench_func(f"codec {name} decode {count}", codec.decode, codec.encode(value), form)

    for name, count in itertools.product(COMPRESSORS, COUNTS):
        compressor = COMPRESSORS[name]
        data = compressor_input(count)
        runner.bench_func(f"compressor {name} compress {count}", compressor.compress, data)
        runner.bench_func(f"compressor {name} decompress {count}", compressor.decompress, compressor.compress(data))

    backends: dict[str, Callable[[], Cache]] = {
        "MemoryBackend": lambda: Cache(MemoryBackend()),
        "SQLiteBackend": lambda: Cache(SQLiteBackend(":memory:")),
        "RedisBackend": lambda: Cache(RedisBackend(redis.Redis.from_url(REDIS_URL)), prefix=_prefix()),
    }
    for backend, make in backends.items():
        runner.bench_func(f"call {backend} hit", _sync_call(make, miss=False))
        runner.bench_func(f"call {backend} miss", _sync_call(make, miss=True))
    runner.bench_func("call MemoryBackend hit, 2 tags and a hook", _hit_with_tags_and_a_hook())
    runner.bench_func(f"call MemoryBackend batch of {ITEMS} hit", _batch(miss=False))
    runner.bench_func(f"call MemoryBackend batch of {ITEMS} miss", _batch(miss=True))

    for library, store in itertools.product(("pashe", "cashews", "aiocache"), ("memory", "redis")):
        for miss in (False, True):
            name = f"compare {library} {store} {'miss' if miss else 'hit'}"
            runner.bench_async_func(name, _async_call(library, store, miss=miss))


def _prefix() -> str:
    return f"bench:{uuid.uuid4().hex}:"


def _sync_call(make: Callable[[], Cache], *, miss: bool) -> Callable[[], User]:
    """A call of a cached function: of one user again and again, or of a new one each time."""
    users = itertools.count()
    function: Callable[[int], User] | None = None

    def call() -> User:
        nonlocal function
        if function is None:
            function = make()(ttl=300)(_user)
        return function(next(users) if miss else 1)

    return call


def _hit_with_tags_and_a_hook() -> Callable[[], User]:
    cache = Cache(MemoryBackend(), prefix="app:", hooks=[_Counting()])
    function = cache(ttl=300, key="user:{user_id}", tags=["users", "user:{user_id}"])(_user)
    return lambda: function(1)


def _batch(*, miss: bool) -> Callable[[], dict[int, User]]:
    cache = Cache(MemoryBackend())

    @cache.batch(ttl=300)
    def get_users(user_ids: list[int]) -> dict[int, User]:
        return {user_id: _user(user_id) for user_id in user_ids}

    starts = itertools.count(step=ITEMS)
    return lambda: get_users(list(range(start := (next(starts) if miss else 0), start + ITEMS)))


def _async_call(library: str, store: str, *, miss: bool) -> Callable[[], Awaitable[User]]:
    """The same async call with each library: its own way to cache a function, made anew in each loop pyperf runs."""
    users = itertools.count()
    functions: dict[asyncio.AbstractEventLoop, Callable[[int], Awaitable[User]]] = {}

    async def call() -> User:
        # a client of Redis serves the loop it was made in alone
        loop = asyncio.get_running_loop()
        if loop not in functions:
            functions[loop] = _async_cached(library, store)
        return await functions[loop](next(users) if miss else 1)

    return call


def _async_cached(library: str, store: str) -> Callable[[int], Awaitable[User]]:
    async def get_user(user_id: int) -> User:
        return _user(user_id)

    prefix = _prefix()
    if library == "pashe":
        backend = (
            AsyncMemoryBackend() if store == "memory" else AsyncRedisBackend(redis.asyncio.Redis.from_url(REDIS_URL))
        )
        return AsyncCache(backend, prefix=prefix)(ttl=300)(get_user)
    if library == "cashews":
        import cashews  # noqa: PLC0415 - an optional comparison, imported where it is measured

        cache = cashews.Cache()
        cache.setup("mem://" if store == "memory" else REDIS_URL)
        return cache(ttl=300, prefix=prefix)(get_user)
    import aiocache  # noqa: PLC0415 - as above

    if store == "memory":
        return cast("Callable[[int], Awaitable[User]]", aiocache.cached(ttl=300, namespace=prefix)(get_user))
    address = urllib.parse.urlsplit(REDIS_URL)
    cached = aiocache.cached(
        ttl=300,
        namespace=prefix,
        cache=aiocache.Cache.REDIS,  # pyright: ignore[reportArgumentType] - aiocache types the cache as its default alone
        endpoint=address.hostname,
        port=address.port,
    )
    return cast("Callable[[int], Awaitable[User]]", cached(get_user))


def _user(user_id: int) -> User:
    return User(id=user_id, name="Ann")


class _Counting(Hook):
    __slots__ = ("calls",)

    def __init__(self) -> None:
        self.calls = 0

    @override
    def on_call(self, event: CallEvent, /) -> None:
        self.calls += 1


if __name__ == "__main__":
    main()

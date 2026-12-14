"""How an async test reaches each store: a function of the request of the test that makes backends of the store.

stores_sync.py does the same for the sync side; a new store is one more entry in each, and one in stores.py.
"""

from __future__ import annotations

import inspect
import urllib.parse
from typing import TYPE_CHECKING, Final

import pytest
import redis.asyncio

from pashe.backends import AsyncMemcachedBackend, AsyncMemoryBackend, AsyncNearCacheBackend, AsyncSQLiteBackend
from pashe.contrib.redis import AsyncRedisBackend
from tests.harness.postgres import async_postgres_backends, asyncpg_backends

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from pashe.backends import AsyncBackend
    from tests.harness.containers import Endpoint

    type Connect = Callable[[], AsyncBackend]
    type Store = Callable[[pytest.FixtureRequest], Connect]


def _memory(_request: pytest.FixtureRequest) -> Connect:
    shared = AsyncMemoryBackend()
    return lambda: shared


def _near(_request: pytest.FixtureRequest) -> Connect:
    return lambda: AsyncNearCacheBackend(AsyncMemoryBackend(), AsyncMemoryBackend())


def _sqlite(request: pytest.FixtureRequest) -> Connect:
    tmp_path: Path = request.getfixturevalue("tmp_path")
    return lambda: AsyncSQLiteBackend(tmp_path / "cache.db")


def _redis(request: pytest.FixtureRequest) -> Connect:
    url: str = request.getfixturevalue("redis_url")
    return lambda: AsyncRedisBackend(redis.asyncio.Redis.from_url(url, socket_timeout=1))


def _cluster(request: pytest.FixtureRequest) -> Connect:
    endpoint: Endpoint = request.getfixturevalue("redis_cluster")
    return lambda: AsyncRedisBackend(
        redis.asyncio.RedisCluster.from_url(endpoint.url, address_remap=endpoint.remap, socket_timeout=1)
    )


def _glide(request: pytest.FixtureRequest) -> Connect:
    glide = pytest.importorskip("glide")  # GLIDE installs only before Python 3.15

    from pashe.contrib.glide import AsyncGlideBackend  # noqa: PLC0415

    redis_url: str = request.getfixturevalue("redis_url")
    url = urllib.parse.urlsplit(redis_url)
    assert url.hostname is not None
    assert url.port is not None
    configuration = glide.GlideClientConfiguration([glide.NodeAddress(url.hostname, url.port)], request_timeout=1000)
    return lambda: AsyncGlideBackend(configuration)


def _glide_cluster(request: pytest.FixtureRequest) -> Connect:
    glide = pytest.importorskip("glide")  # GLIDE installs only before Python 3.15

    from pashe.contrib.glide import AsyncGlideBackend  # noqa: PLC0415

    if "address_resolver" not in inspect.signature(glide.GlideClusterClientConfiguration).parameters:
        pytest.skip("GLIDE before 2.5 cannot map the addresses of the nodes of the cluster in Docker")
    endpoint: Endpoint = request.getfixturevalue("redis_cluster")
    configuration = glide.GlideClusterClientConfiguration(
        [glide.NodeAddress(*endpoint.address)],
        request_timeout=1000,
        address_resolver=lambda host, port: endpoint.remap((host, port)),
    )
    return lambda: AsyncGlideBackend(configuration)


def _memcached(request: pytest.FixtureRequest) -> Connect:
    host, port = request.getfixturevalue("memcached_address")
    return lambda: AsyncMemcachedBackend(host, port=port)


def _postgres(request: pytest.FixtureRequest) -> Connect:
    url: str = request.getfixturevalue("postgres_table")
    return async_postgres_backends(url)


def _asyncpg(request: pytest.FixtureRequest) -> Connect:
    url: str = request.getfixturevalue("postgres_table")
    return asyncpg_backends(url)


STORES: Final[dict[str, Store]] = {
    "memory": _memory,
    "sqlite": _sqlite,
    "near": _near,
    "redis": _redis,
    "cluster": _cluster,
    "glide": _glide,
    "glide-cluster": _glide_cluster,
    "memcached": _memcached,
    "postgres": _postgres,
    "asyncpg": _asyncpg,
}

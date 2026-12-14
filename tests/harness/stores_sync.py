"""How a sync test reaches each store: a function of the request of the test that makes backends of the store.

stores_async.py does the same for the async side; asyncpg has no sync side, so a sync test over it is skipped.
"""

from __future__ import annotations

import inspect
import urllib.parse
from typing import TYPE_CHECKING, Final

import pytest
import redis

from pashe.backends import MemcachedBackend, MemoryBackend, NearCacheBackend, SQLiteBackend
from pashe.contrib.redis import RedisBackend
from tests.harness.postgres import postgres_backends

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from pashe.backends import Backend
    from tests.harness.containers import Endpoint

    type Connect = Callable[[], Backend]
    type Store = Callable[[pytest.FixtureRequest], Connect]


def _memory(_request: pytest.FixtureRequest) -> Connect:
    shared = MemoryBackend()
    return lambda: shared


def _near(_request: pytest.FixtureRequest) -> Connect:
    return lambda: NearCacheBackend(MemoryBackend(), MemoryBackend())


def _sqlite(request: pytest.FixtureRequest) -> Connect:
    tmp_path: Path = request.getfixturevalue("tmp_path")
    return lambda: SQLiteBackend(tmp_path / "cache.db")


def _redis(request: pytest.FixtureRequest) -> Connect:
    url: str = request.getfixturevalue("redis_url")
    return lambda: RedisBackend(redis.Redis.from_url(url, socket_timeout=1))


def _cluster(request: pytest.FixtureRequest) -> Connect:
    endpoint: Endpoint = request.getfixturevalue("redis_cluster")
    return lambda: RedisBackend(
        redis.RedisCluster.from_url(endpoint.url, address_remap=endpoint.remap, socket_timeout=1)
    )


def _glide(request: pytest.FixtureRequest) -> Connect:
    glide = pytest.importorskip("glide_sync")  # GLIDE installs only before Python 3.15

    from pashe.contrib.glide import GlideBackend  # noqa: PLC0415

    redis_url: str = request.getfixturevalue("redis_url")
    url = urllib.parse.urlsplit(redis_url)
    assert url.hostname is not None
    assert url.port is not None
    configuration = glide.GlideClientConfiguration([glide.NodeAddress(url.hostname, url.port)], request_timeout=1000)
    return lambda: GlideBackend(configuration)


def _glide_cluster(request: pytest.FixtureRequest) -> Connect:
    glide = pytest.importorskip("glide_sync")  # GLIDE installs only before Python 3.15

    from pashe.contrib.glide import GlideBackend  # noqa: PLC0415

    if "address_resolver" not in inspect.signature(glide.GlideClusterClientConfiguration).parameters:
        pytest.skip("GLIDE before 2.5 cannot map the addresses of the nodes of the cluster in Docker")
    endpoint: Endpoint = request.getfixturevalue("redis_cluster")
    configuration = glide.GlideClusterClientConfiguration(
        [glide.NodeAddress(*endpoint.address)],
        request_timeout=1000,
        address_resolver=lambda host, port: endpoint.remap((host, port)),
    )
    return lambda: GlideBackend(configuration)


def _memcached(request: pytest.FixtureRequest) -> Connect:
    host, port = request.getfixturevalue("memcached_address")
    return lambda: MemcachedBackend(host, port=port)


def _postgres(request: pytest.FixtureRequest) -> Connect:
    url: str = request.getfixturevalue("postgres_table")
    return postgres_backends(url)


def _asyncpg(_request: pytest.FixtureRequest) -> Connect:
    pytest.skip("asyncpg is async alone")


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

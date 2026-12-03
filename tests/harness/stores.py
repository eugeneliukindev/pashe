"""The stores the tests run over, and how a test reaches one: a new store is one more entry here.

A store gets the request of the test, for the URL of its server, and the side, and gives how
to connect a process to it.
"""

from __future__ import annotations

import importlib.util
import urllib.parse
from typing import TYPE_CHECKING, Final

import pytest

from tests.harness.postgres import async_postgres_backends, asyncpg_backends, postgres_backends

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from tests.harness.containers import Endpoint
    from tests.harness.helpers import EitherBackend, Side

    type Connect = Callable[[], EitherBackend]
    type Store = Callable[[pytest.FixtureRequest, Side], Connect]


def _memory(_request: pytest.FixtureRequest, side: Side) -> Connect:
    shared = side.memory()
    return lambda: shared


def _sqlite(request: pytest.FixtureRequest, side: Side) -> Connect:
    tmp_path: Path = request.getfixturevalue("tmp_path")
    return lambda: side.sqlite(tmp_path / "cache.db")


def _redis(request: pytest.FixtureRequest, side: Side) -> Connect:
    url: str = request.getfixturevalue("redis_url")
    return lambda: side.redis(url)


def _cluster(request: pytest.FixtureRequest, side: Side) -> Connect:
    endpoint: Endpoint = request.getfixturevalue("redis_cluster")
    return lambda: side.redis_cluster(endpoint)


def _glide(request: pytest.FixtureRequest, side: Side) -> Connect:
    glide = pytest.importorskip("glide")  # GLIDE installs only before Python 3.15

    from pashe.contrib.glide import AsyncGlideBackend, GlideBackend  # noqa: PLC0415

    url = urllib.parse.urlsplit(request.getfixturevalue("redis_url"))
    assert url.hostname is not None
    assert url.port is not None
    configuration = glide.GlideClientConfiguration([glide.NodeAddress(url.hostname, url.port)], request_timeout=1000)
    backend = AsyncGlideBackend if side.is_async else GlideBackend
    return lambda: backend(configuration)


def _glide_cluster(request: pytest.FixtureRequest, side: Side) -> Connect:
    glide = pytest.importorskip("glide")  # GLIDE installs only before Python 3.15

    from pashe.contrib.glide import AsyncGlideBackend, GlideBackend  # noqa: PLC0415

    endpoint: Endpoint = request.getfixturevalue("redis_cluster")
    configuration = glide.GlideClusterClientConfiguration(
        [glide.NodeAddress(*endpoint.address)],
        request_timeout=1000,
        address_resolver=lambda host, port: endpoint.remap((host, port)),
    )
    backend = AsyncGlideBackend if side.is_async else GlideBackend
    return lambda: backend(configuration)


def _memcached(request: pytest.FixtureRequest, side: Side) -> Connect:
    host, port = request.getfixturevalue("memcached_address")
    return lambda: side.memcached(host, port)


def _postgres(request: pytest.FixtureRequest, side: Side) -> Connect:
    url: str = request.getfixturevalue("postgres_table")
    return async_postgres_backends(url) if side.is_async else postgres_backends(url)


def _asyncpg(request: pytest.FixtureRequest, side: Side) -> Connect:
    if not side.is_async:
        pytest.skip("asyncpg is async alone")
    url: str = request.getfixturevalue("postgres_table")
    return asyncpg_backends(url)


IN_PROCESS: Final[dict[str, Store]] = {"memory": _memory, "sqlite": _sqlite}
SERVED: Final[dict[str, Store]] = {
    "redis": _redis,
    "cluster": _cluster,
    "glide": _glide,
    "glide-cluster": _glide_cluster,
    "memcached": _memcached,
    "postgres": _postgres,
    "asyncpg": _asyncpg,
}
STORES: Final = IN_PROCESS | SERVED
_NEEDS_GLIDE: Final = pytest.mark.skipif(
    importlib.util.find_spec("glide") is None, reason="GLIDE has no build for Python 3.15 nor for one without the GIL"
)
STORE_PARAMS: Final = [
    *(pytest.param(name) for name in IN_PROCESS),
    pytest.param("redis", marks=pytest.mark.redis),
    # one process runs the tests of the cluster: each would start one of its own, three containers at once
    pytest.param("cluster", marks=[pytest.mark.cluster, pytest.mark.xdist_group("cluster")]),
    pytest.param("glide", marks=[pytest.mark.redis, _NEEDS_GLIDE]),
    pytest.param("glide-cluster", marks=[pytest.mark.cluster, pytest.mark.xdist_group("cluster"), _NEEDS_GLIDE]),
    pytest.param("memcached", marks=pytest.mark.memcached),
    pytest.param("postgres", marks=pytest.mark.postgres),
    pytest.param("asyncpg", marks=pytest.mark.postgres),
]

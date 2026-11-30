"""The servers of a run: the options that pick them, and the fixtures of the tests, the examples and the benchmarks.

A plugin that addopts loads: a conftest under tests is not read by a run of docs/examples alone. Each
test process starts its own of each when its first test asks for one.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.harness.catalog import CLUSTERS, DEFAULT, MEMCACHED, REDIS

if TYPE_CHECKING:
    from collections.abc import Iterator

    from tests.harness.containers import Cluster, Endpoint, Server


def pytest_addoption(parser: pytest.Parser) -> None:
    group = parser.getgroup("servers", "the servers of the tests, started in Docker")
    group.addoption("--redis", choices=list(REDIS), default=DEFAULT.redis, help="default: %(default)s")
    group.addoption("--cluster", choices=list(CLUSTERS), default=DEFAULT.cluster, help="default: %(default)s")
    group.addoption("--memcached", choices=list(MEMCACHED), default=DEFAULT.memcached, help="default: %(default)s")


@pytest.fixture(scope="session")
def redis_server(pytestconfig: pytest.Config) -> Server:
    return REDIS[pytestconfig.option.redis]


@pytest.fixture(scope="session")
def cluster_server(pytestconfig: pytest.Config) -> Server | Cluster:
    return CLUSTERS[pytestconfig.option.cluster]


@pytest.fixture(scope="session")
def redis_url(redis_server: Server) -> Iterator[str]:
    """The URL of the Redis of this test process."""
    with redis_server.running() as endpoint:
        yield endpoint.url


@pytest.fixture(scope="session")
def redis_cluster(cluster_server: Server | Cluster) -> Iterator[Endpoint]:
    """The Redis Cluster of this test process: a client takes its url, and its remap to find the other nodes."""
    with cluster_server.running() as endpoint:
        yield endpoint


@pytest.fixture(scope="session")
def memcached_address(pytestconfig: pytest.Config) -> Iterator[tuple[str, int]]:
    """The host and the port of the memcached of this test process."""
    with MEMCACHED[pytestconfig.option.memcached].running() as endpoint:
        yield endpoint.address

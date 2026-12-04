"""The servers of a run: the options that pick them, and the fixtures of the tests, the examples and the benchmarks.

A plugin that addopts loads: a conftest under tests is not read by a run of docs/examples alone. Each
test process starts its own of each when its first test asks for one.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

import pytest

from tests.harness.catalog import CLUSTERS, DEFAULT, MEMCACHED, NATS, POSTGRES, REDIS
from tests.harness.toxiproxy import Toxiproxy, running_toxiproxy

if TYPE_CHECKING:
    from collections.abc import Iterator

    from tests.harness.containers import Cluster, Endpoint, Server


# the fixtures below that start a server: a test that takes one, however deep in its fixtures, needs Docker
_SERVER_FIXTURES: Final = frozenset(
    {
        "redis_server",
        "cluster_server",
        "redis_url",
        "redis_cluster",
        "memcached_address",
        "postgres_url",
        "postgres_table",
        "nats_url",
        "toxiproxy",
    }
)


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if _SERVER_FIXTURES.intersection(getattr(item, "fixturenames", ())):
            item.add_marker(pytest.mark.server)


def pytest_addoption(parser: pytest.Parser) -> None:
    group = parser.getgroup("servers", "the servers of the tests, started in Docker")
    group.addoption("--redis", choices=list(REDIS), default=DEFAULT.redis, help="default: %(default)s")
    group.addoption("--cluster", choices=list(CLUSTERS), default=DEFAULT.cluster, help="default: %(default)s")
    group.addoption("--memcached", choices=list(MEMCACHED), default=DEFAULT.memcached, help="default: %(default)s")
    group.addoption("--postgres", choices=list(POSTGRES), default=DEFAULT.postgres, help="default: %(default)s")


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


@pytest.fixture(scope="session")
def postgres_url(pytestconfig: pytest.Config) -> Iterator[str]:
    """The URL of the Postgres of this test process."""
    with POSTGRES[pytestconfig.option.postgres].running() as endpoint:
        host, port = endpoint.address
        yield f"postgresql://postgres@{host}:{port}/postgres"


@pytest.fixture(scope="session")
def postgres_table(postgres_url: str) -> str:
    """The URL of the Postgres of this test process, with the table of the backends in it."""
    import psycopg_pool  # noqa: PLC0415 - of the psycopg extra: the plugin is loaded without it too

    from pashe.contrib.psycopg import PsycopgBackend  # noqa: PLC0415 - as above

    with psycopg_pool.ConnectionPool(postgres_url, min_size=1, open=True) as pool:
        PsycopgBackend(pool).create_table()
    return postgres_url


@pytest.fixture(scope="session")
def nats_url() -> Iterator[str]:
    """The URL of the NATS of this test process."""
    with NATS["nats-2"].running() as endpoint:
        host, port = endpoint.address
        yield f"nats://{host}:{port}"


@pytest.fixture(scope="session")
def toxiproxy() -> Iterator[Toxiproxy]:
    """The Toxiproxy of this test process, for a network that fails as a real one does."""
    with running_toxiproxy() as running:
        yield running

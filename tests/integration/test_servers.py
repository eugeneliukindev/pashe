"""Each server of the run lacks what its row of tests/harness/catalog.py says, so no test is skipped for nothing."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from redis import Redis, RedisCluster, RedisError

from tests.harness.containers import Feature

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.harness.containers import Cluster, Endpoint, Server


@pytest.mark.redis
def test_the_redis_lacks_what_its_row_says(redis_url: str, redis_server: Server, key_prefix: str) -> None:
    with Redis.from_url(redis_url, socket_timeout=1) as client:
        lacked = _lacked(client, f"{key_prefix}n")

    assert lacked == redis_server.lacks


@pytest.mark.cluster
@pytest.mark.xdist_group("cluster")
def test_the_cluster_lacks_what_its_row_says(
    redis_cluster: Endpoint,
    cluster_server: Server | Cluster,
    key_prefix: str,
) -> None:
    client = RedisCluster.from_url(redis_cluster.url, address_remap=redis_cluster.remap, socket_timeout=1)
    lacked = _lacked(client, f"{key_prefix}n")
    client.close()
    client.disconnect_connection_pools()  # type: ignore[no-untyped-call]

    assert lacked == cluster_server.lacks


@pytest.mark.cluster
@pytest.mark.xdist_group("cluster")
def test_the_tests_of_the_cluster_run_in_one_process(request: pytest.FixtureRequest, worker_id: str) -> None:
    if worker_id == "master":
        pytest.skip("one process runs every test")

    # how xdist groups: pytest 9.2 broke it without an error
    assert request.node.nodeid.endswith("@cluster")


def _refuses(command: Callable[[], object]) -> str:
    """The error the server answers command with, or no text."""
    try:
        command()
    except RedisError as error:
        return str(error)
    return ""


def _lacked(client: Redis | RedisCluster, key: str) -> set[Feature]:
    client.set(key, 2**63 - 1, ex=60)
    sharded = _refuses(lambda: client.spublish("pashe:probe", ""))
    overflow = _refuses(lambda: client.incrby(key, 1))
    return {
        feature
        for feature, lacks in (
            (Feature.SHARDED_PUBSUB, bool(sharded)),
            (Feature.OVERFLOW_ERROR, "overflow" not in overflow),
        )
        if lacks
    }

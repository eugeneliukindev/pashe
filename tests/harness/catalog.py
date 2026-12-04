"""The servers the tests run against: a row is a container and how it starts, and a new one is one more row."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from tests.harness.containers import Cluster, Feature, Server

_REDIS_PORT: Final = 6379
_MEMCACHED_PORT: Final = 11211
_POSTGRES_PORT: Final = 5432
_NATS_PORT: Final = 4222

# KeyDB 6.3.4: no tag of a version covers both amd64 and arm64
_KEYDB: Final = "eqalpha/keydb@sha256:f1d60f12cb3c933b169886657333a17018580c0fdbde5c3b3717e652e7af3f0a"

_BEFORE_REDIS_7: Final = frozenset((Feature.SHARDED_PUBSUB,))
_BASH_READY: Final = "bash -c '</dev/tcp/127.0.0.1/{port}'"  # the image of Garnet has no redis-cli
_MEMCACHED_READY: Final = "nc -z 127.0.0.1 {port}"
_GARNET: Final = frozenset((Feature.OVERFLOW_ERROR,))

REDIS: Final = {
    "redis-6.2": Server("redis:6.2.24-alpine", _REDIS_PORT, lacks=_BEFORE_REDIS_7),
    "redis-7.4": Server("redis:7.4.12-alpine", _REDIS_PORT),
    "redis-8": Server("redis:8.10.3-alpine", _REDIS_PORT),
    "valkey-7.2": Server("valkey/valkey:7.2.16-alpine", _REDIS_PORT),
    "valkey-8": Server("valkey/valkey:8.1.12-alpine", _REDIS_PORT),
    "valkey-9": Server("valkey/valkey:9.2.0-alpine", _REDIS_PORT),
    "keydb-6.3": Server(_KEYDB, _REDIS_PORT, lacks=_BEFORE_REDIS_7),
    "dragonfly": Server("docker.dragonflydb.io/dragonflydb/dragonfly:v2.0.2", _REDIS_PORT),
    # without --lua Garnet runs no scripts; without the other one two calls interleave, so a lock has two holders
    "garnet-2.2": Server(
        "ghcr.io/microsoft/garnet:2.2.14",
        _REDIS_PORT,
        command="--lua --lua-transaction-mode",
        ready=_BASH_READY,
        lacks=_BEFORE_REDIS_7 | _GARNET,
    ),
}
CLUSTERS: Final[dict[str, Server | Cluster]] = {
    "redis-6.2-cluster": Cluster(
        Server("redis:6.2.24-alpine", _REDIS_PORT, command="redis-server --cluster-enabled yes", lacks=_BEFORE_REDIS_7)
    ),
    # Redis 8.12 refuses a cluster bus with no TLS unless told that trusted hosts alone reach it
    "redis-8-cluster": Cluster(
        Server(
            "redis:8.10.3-alpine",
            _REDIS_PORT,
            command="redis-server --cluster-enabled yes --cluster-bus-port-protected-mode no",
        )
    ),
    "valkey-7.2-cluster": Cluster(
        Server("valkey/valkey:7.2.16-alpine", _REDIS_PORT, command="valkey-server --cluster-enabled yes")
    ),
    "valkey-9-cluster": Cluster(
        Server("valkey/valkey:9.2.0-alpine", _REDIS_PORT, command="valkey-server --cluster-enabled yes")
    ),
    "keydb-6.3-cluster": Cluster(
        Server(
            _KEYDB,
            _REDIS_PORT,
            command="keydb-server --cluster-enabled yes --protected-mode no",
            lacks=_BEFORE_REDIS_7,
        )
    ),
    # one node that answers as a cluster of itself
    "dragonfly-cluster": Server(
        "docker.dragonflydb.io/dragonflydb/dragonfly:v2.0.2",
        _REDIS_PORT,
        command="dragonfly --logtostderr --cluster_mode=emulated",
    ),
    "garnet-2.2-cluster": Cluster(
        Server(
            "ghcr.io/microsoft/garnet:2.2.14",
            _REDIS_PORT,
            command="--lua --lua-transaction-mode --cluster",
            ready=_BASH_READY,
            lacks=_GARNET,
        )
    ),
}
MEMCACHED: Final = {
    "memcached-1.6.13": Server(
        "memcached:1.6.13-alpine", _MEMCACHED_PORT, ready=_MEMCACHED_READY
    ),  # before it, CAS deletes fail
    "memcached-1.6": Server("memcached:1.6.45-alpine", _MEMCACHED_PORT, ready=_MEMCACHED_READY),
}

# over the network: its first start listens on a socket alone, and then starts again
_POSTGRES_READY: Final = "pg_isready -h 127.0.0.1 -p {port} -U postgres"
_POSTGRES_OPTIONS: Final = {"POSTGRES_HOST_AUTH_METHOD": "trust", "PGDATA": "/data/postgres"}  # in memory
POSTGRES: Final = {
    "postgres-14": Server(
        "postgres:14",  # Debian: on a new kernel the Alpine build writes its pg_hba.conf as garbage and stops
        _POSTGRES_PORT,
        command="-c fsync=off -c max_connections=300",
        ready=_POSTGRES_READY,
        environment=_POSTGRES_OPTIONS,
    ),
    "postgres-18": Server(
        "postgres:18-alpine",
        _POSTGRES_PORT,
        command="-c fsync=off -c max_connections=300",
        ready=_POSTGRES_READY,
        environment=_POSTGRES_OPTIONS,
    ),
}
NATS: Final = {
    "nats-2": Server("nats:2-alpine", _NATS_PORT, ready=_MEMCACHED_READY),
}


@dataclass(frozen=True, slots=True, kw_only=True)
class Servers:
    """The servers one run takes, by name, one of each kind."""

    redis: str
    cluster: str
    memcached: str
    postgres: str


DEFAULT: Final = Servers(redis="redis-8", cluster="redis-8-cluster", memcached="memcached-1.6", postgres="postgres-18")
LOWEST: Final = Servers(
    redis="redis-6.2", cluster="redis-6.2-cluster", memcached="memcached-1.6.13", postgres="postgres-14"
)

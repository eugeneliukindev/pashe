"""The stores the tests run over, by name: stores_async.py and stores_sync.py make the backends of each.

A new store is one more entry here, with the marks of its server, and one in each of those.
"""

from __future__ import annotations

import importlib.util
from typing import Final

import pytest

# the stores out of the process of the test: their keys go under a prefix of the test
SERVED: Final = ("redis", "cluster", "glide", "glide-cluster", "memcached", "postgres", "asyncpg")
_NEEDS_GLIDE: Final = pytest.mark.skipif(
    importlib.util.find_spec("glide") is None, reason="GLIDE has no build for Python 3.15 nor for one without the GIL"
)
STORE_PARAMS: Final = [
    pytest.param("memory", id="memory"),
    pytest.param("sqlite", id="sqlite"),
    pytest.param("redis", marks=pytest.mark.redis, id="redis"),
    # one process runs the tests of the cluster: each would start one of its own, three containers at once
    pytest.param("cluster", marks=[pytest.mark.cluster, pytest.mark.xdist_group("cluster")], id="redis-cluster"),
    pytest.param("glide", marks=[pytest.mark.redis, _NEEDS_GLIDE], id="glide"),
    pytest.param(
        "glide-cluster",
        marks=[pytest.mark.cluster, pytest.mark.xdist_group("cluster"), _NEEDS_GLIDE],
        id="glide-cluster",
    ),
    pytest.param("memcached", marks=pytest.mark.memcached, id="memcached"),
    pytest.param("postgres", marks=pytest.mark.postgres, id="postgres-psycopg"),
    pytest.param("asyncpg", marks=pytest.mark.postgres, id="postgres-asyncpg"),
]

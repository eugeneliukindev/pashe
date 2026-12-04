"""What the sync memcached backend does as threads share it, and the options it refuses as it is made."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING

import pytest

from pashe.backends import MemcachedBackend
from pashe.errors import InvalidOptionsError

if TYPE_CHECKING:
    from collections.abc import Iterator


@pytest.fixture
def backend(memcached_address: tuple[str, int]) -> Iterator[MemcachedBackend]:
    """A backend over the memcached of this test process, closed however the test ends."""
    host, port = memcached_address
    created = MemcachedBackend(host, port=port)
    yield created
    created.close()


@pytest.mark.memcached
def test_counts_from_many_threads_add_up(backend: MemcachedBackend, key_prefix: str) -> None:
    with ThreadPoolExecutor(8) as pool:
        counts = list(pool.map(lambda _: backend.incr(f"{key_prefix}n", 1), range(50)))

    assert sorted(counts) == list(range(1, 51))


def test_a_port_that_is_not_one_is_refused() -> None:
    with pytest.raises(InvalidOptionsError, match="the port of memcached"):
        MemcachedBackend("localhost", port=0)


def test_a_timeout_that_waits_for_nothing_is_refused() -> None:
    with pytest.raises(InvalidOptionsError, match="how long a call waits for memcached"):
        MemcachedBackend("localhost", timeout=0)

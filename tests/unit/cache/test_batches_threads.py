"""Cached batch functions of a Cache alone: the fallback keeps what a batch could not write."""

from __future__ import annotations

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.options import Fallback
from tests.harness.helpers import WritesFail


def test_a_batch_keeps_in_the_fallback_what_it_could_not_write() -> None:
    backend = WritesFail()
    asked: list[list[int]] = []
    with Cache(backend, fallback=Fallback(MemoryBackend())) as cache:

        @cache.batch(ttl=60, key="item:{}")
        def get_items(ids: list[int]) -> dict[int, int]:
            asked.append(ids)
            return {item_id: item_id * 10 for item_id in ids}

        backend.writes_broken = True

        get_items([1])
        backend.down = True
        items = get_items([1])

    assert items == {1: 10}
    assert asked == [[1]]

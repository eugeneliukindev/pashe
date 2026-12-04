"""What only the memory backend does: limits and expiry by its clock."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from pashe.backends import MemoryBackend
from pashe.errors import EntryTooLargeError, InvalidOptionsError

if TYPE_CHECKING:
    from tests.harness.helpers import Clock


def test_expired_entry_is_a_miss(clock: Clock) -> None:
    backend = MemoryBackend(clock=clock)
    backend.set("k", b"v", ttl=10)
    clock.now += 9.5
    assert backend.ttl("k") == 0.5
    clock.now += 0.5
    assert backend.get("k") is None


def test_what_is_left_of_a_ttl_is_never_more_than_it(clock: Clock) -> None:
    clock.now = 8191.610680565681  # where (now + 60) - now in floats comes out past 60
    backend = MemoryBackend(clock=clock)
    backend.set("k", b"1", ttl=60)

    left = backend.ttl("k")

    assert left == 60


def test_clear_removes_every_entry() -> None:
    backend = MemoryBackend()
    backend.set_many({"a": b"1", "b": b"2"})
    backend.clear()
    assert backend.get_many(["a", "b"]) == [None, None]
    backend.set("c", b"3")
    assert backend.get("c") == b"3"


def test_evicts_an_entry_read_since_the_hand_passed_it_last() -> None:
    backend = MemoryBackend(max_entries=2)
    backend.set("a", b"1")
    backend.set("b", b"2")
    backend.get("a")
    backend.set("c", b"3")
    assert backend.get_many(["a", "b", "c"]) == [b"1", None, b"3"]


def test_sieve_keeps_an_entry_read_before_the_ones_read_never() -> None:
    backend = MemoryBackend(max_entries=3)
    backend.set("hot", b"1")
    # read once, long before the others came: an LRU would evict it first
    backend.get("hot")
    for key in ("b", "c", "d", "e"):
        backend.set(key, b"1")
    assert backend.get_many(["hot", "b", "c", "d", "e"]) == [b"1", None, None, b"1", b"1"]


def test_max_bytes() -> None:
    backend = MemoryBackend(max_bytes=4)
    backend.set("a", b"1")
    backend.set("b", b"22")
    assert backend.get_many(["a", "b"]) == [None, b"22"]
    with pytest.raises(EntryTooLargeError):
        backend.set("b", b"4444")
    assert backend.get("b") is None


@pytest.mark.parametrize(
    ("max_entries", "max_bytes"),
    [
        pytest.param(0, None, id="no-entries"),
        pytest.param(1000, 0, id="no-bytes"),
    ],
)
def test_rejects_limits_that_are_not_positive(max_entries: int, max_bytes: int | None) -> None:
    with pytest.raises(InvalidOptionsError):
        MemoryBackend(max_entries=max_entries, max_bytes=max_bytes)


def test_a_live_lock_or_counter_is_evicted_last() -> None:
    backend = MemoryBackend(max_entries=3)
    backend.add("lock", b"owner", ttl=10)
    backend.incr("rate", 1, ttl=10)
    for key in ("a", "b", "c"):
        backend.set(key, b"1")
    assert backend.get_many(["lock", "rate", "a", "b", "c"]) == [b"owner", b"1", None, None, b"1"]
    backend.add("other", b"owner", ttl=10)
    backend.add("third", b"owner", ttl=10)
    assert backend.get_many(["lock", "rate", "other", "third"]) == [None, b"1", b"owner", b"owner"]

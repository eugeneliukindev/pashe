"""The calls to the backend each operation makes, as docs/deep-dive/cost.md tells them."""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING, override

import pytest

from pashe import Cache, Locks, RateLimiter
from pashe.backends import Backend, MemoryBackend
from pashe.limits import FixedWindow, SlidingWindow
from pashe.options import Stampede

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from pashe import CachedBatchFunction


@pytest.mark.parametrize(
    ("operation", "calls"),
    [
        pytest.param(
            lambda backend: Cache(backend).invalidate_tags("user:1", "team:7"),
            {"set_many": 1},
            id="invalidating-two-tags",
        ),
        pytest.param(
            lambda backend: RateLimiter(backend).count(SlidingWindow(calls=10, per=60), "ip"),
            {"incr": 1, "get": 1},
            id="counting-in-a-sliding-window",
        ),
        pytest.param(
            lambda backend: RateLimiter(backend).count(FixedWindow(calls=10, per=60), "ip"),
            {"incr": 1, "ttl": 1},
            id="counting-in-a-fixed-window",
        ),
        pytest.param(lambda backend: Locks(backend).try_lock("job", ttl=30), {"add": 1}, id="trying-a-lock"),
    ],
)
def test_an_operation_makes_the_calls_the_page_tells(
    operation: Callable[[Backend], object], calls: dict[str, int]
) -> None:
    backend = _Counting()

    operation(backend)

    assert backend.calls == calls


def test_a_lock_block_takes_and_releases_in_two_calls() -> None:
    backend = _Counting()
    locks = Locks(backend)

    with locks.lock("job", ttl=30):
        pass

    assert backend.calls == {"add": 1, "delete_if_equals": 1}


@pytest.mark.parametrize(
    ("operation", "calls"),
    [
        pytest.param(lambda items: items.get([1, 2]), {"get_many": 1}, id="get"),
        pytest.param(lambda items: items.set({1: 1, 2: 2}), {"get_many": 1, "set_many": 1}, id="set"),
        pytest.param(lambda items: items.refresh([1, 2]), {"get_many": 1, "set_many": 1}, id="refresh"),
        pytest.param(
            lambda items: items.refresh([0, 1]),
            {"get_many": 1, "set_many": 1, "delete_many": 1},
            id="refresh-that-leaves-an-item-out",
        ),
        pytest.param(lambda items: items.delete([1, 2]), {"delete_many": 1}, id="delete"),
    ],
)
def test_a_method_of_a_batch_makes_the_calls_the_page_tells(
    operation: Callable[[CachedBatchFunction[int, int]], object], calls: dict[str, int]
) -> None:
    backend = _Counting()
    items = Cache(backend).batch(ttl=60, key="item:{}")(_left_out)
    items([1, 2])
    backend.calls.clear()

    operation(items)

    assert backend.calls == calls


def _plain(cache: Cache) -> Callable[[], object]:
    @cache(ttl=60, key="user:1")
    def get_user() -> int:
        return 1

    return get_user


def _tagged(cache: Cache) -> Callable[[], object]:
    @cache(ttl=60, key="user:1", tags=["user:1", "team:7"])
    def get_user() -> int:
        return 1

    return get_user


def _locked(cache: Cache) -> Callable[[], object]:
    @cache(ttl=60, key="user:1", stampede=Stampede(lock_ttl=5))
    def get_user() -> int:
        return 1

    return get_user


@pytest.mark.parametrize(
    ("make", "warm", "calls"),
    [
        pytest.param(_plain, False, {"get_many": 1, "add": 2, "set": 1}, id="first-miss"),
        pytest.param(_plain, True, {"get_many": 1}, id="hit"),
        pytest.param(_tagged, False, {"get_many": 1, "add": 4, "set": 1}, id="first-miss-with-two-new-tags"),
        pytest.param(_tagged, True, {"get_many": 1}, id="hit-with-two-tags"),
        pytest.param(
            _locked,
            False,
            {"get_many": 2, "add": 3, "set": 1, "delete_if_equals": 1},
            id="first-miss-under-a-lock",
        ),
    ],
)
def test_a_cached_call_makes_the_calls_the_page_tells(
    make: Callable[[Cache], Callable[[], object]],
    *,
    warm: bool,
    calls: dict[str, int],
) -> None:
    backend = _Counting()
    get_user = make(Cache(backend))
    if warm:
        get_user()
        backend.calls.clear()

    get_user()

    assert backend.calls == calls


class _Counting(MemoryBackend):
    """A memory backend that counts its calls by name: each is one round trip to Redis."""

    def __init__(self) -> None:
        super().__init__()

        self.calls: Counter[str] = Counter()

    @override
    def get(self, key: str, /) -> bytes | None:
        self.calls["get"] += 1
        return super().get(key)

    @override
    def get_many(self, keys: Sequence[str], /) -> list[bytes | None]:
        self.calls["get_many"] += 1
        return super().get_many(keys)

    @override
    def set(
        self,
        key: str,
        value: bytes,
        /,
        *,
        ttl: float | None = None,
    ) -> None:
        self.calls["set"] += 1
        super().set(key, value, ttl=ttl)

    @override
    def set_many(self, values: Mapping[str, bytes], /, *, ttl: float | None = None) -> None:
        self.calls["set_many"] += 1
        super().set_many(values, ttl=ttl)

    @override
    def add(
        self,
        key: str,
        value: bytes,
        /,
        *,
        ttl: float | None = None,
    ) -> bool:
        self.calls["add"] += 1
        return super().add(key, value, ttl=ttl)

    @override
    def delete(self, key: str, /) -> bool:
        self.calls["delete"] += 1
        return super().delete(key)

    @override
    def delete_if_equals(self, key: str, value: bytes, /) -> bool:
        self.calls["delete_if_equals"] += 1
        return super().delete_if_equals(key, value)

    @override
    def delete_many(self, keys: Sequence[str], /) -> int:
        self.calls["delete_many"] += 1
        return super().delete_many(keys)

    @override
    def incr(
        self,
        key: str,
        by: int,
        /,
        *,
        ttl: float | None = None,
    ) -> int:
        self.calls["incr"] += 1
        return super().incr(key, by, ttl=ttl)

    @override
    def ttl(self, key: str, /) -> float | None:
        self.calls["ttl"] += 1
        return super().ttl(key)


def _left_out(ids: list[int]) -> dict[int, int]:
    return {item_id: item_id for item_id in ids if item_id > 0}

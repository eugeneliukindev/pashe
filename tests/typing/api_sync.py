"""What the type checkers see of the sync API: read by mypy and pyright, never run."""

from __future__ import annotations

from typing import assert_type

from pashe import (
    Cache,
    CachedBatchFunction,
    CachedFunction,
    Locks,
    RateLimiter,
    Values,
)
from pashe.backends import MemoryBackend
from pashe.limits import FixedWindow, RateLimitState
from pashe.locks import Lock

cache = Cache(MemoryBackend())
locks = Locks(MemoryBackend())
limiter = RateLimiter(MemoryBackend())
names = cache.values("names", str, ttl=60)
values: Values[str] = names


class Users:
    @cache(ttl=60)
    def name(self, user_id: int) -> str:
        return str(user_id)


unbound: CachedFunction[[Users, int], str] = Users.name
bound: CachedFunction[[int], str] = Users().name


@cache(ttl=60)
def get_name(user_id: int) -> str:
    return str(user_id)


# the objects of the decorators, with the signature of the function, a method bound as a function would be
cached: CachedFunction[[int], str] = get_name


@cache.batch(ttl=60)
def get_names(user_ids: list[int]) -> dict[int, str]:
    return {user_id: str(user_id) for user_id in user_ids}


batch: CachedBatchFunction[int, str] = get_names


@locks.locked(ttl=10)
def charge(order_id: int) -> str:
    return str(order_id)


@limiter.limited(FixedWindow(calls=5, per=60), key="logins")
def login(user_id: int) -> bool:
    return user_id > 0


def load_name() -> str:
    return "Ann"


def check() -> None:
    assert_type(get_name(1), str)
    assert_type(get_name.get(1), str | None)
    assert_type(get_name.refresh(1), str)
    assert_type(get_name.set("Ann", 1), None)
    assert_type(get_name.delete(1), bool)
    assert_type(get_name.invalidate_all(), None)
    get_name("1")  # type: ignore[arg-type]  # the arguments of the function, checked

    assert_type(Users().name(1), str)

    assert_type(names.get_or_load("user:1", load_name), str)
    assert_type(names.get("user:1"), str | None)
    assert_type(names.get("user:1", 0), str | int)
    assert_type(names.get_many(["user:1"]), dict[str, str])
    assert_type(names.delete_many(["user:1"]), int)
    names.set(1, "user:1")  # type: ignore[arg-type]  # the key comes first, then a value of the type

    assert_type(get_names([1, 2]), dict[int, str])
    assert_type(get_names.get([1]), dict[int, str])
    assert_type(get_names.set({1: "Ann"}), None)
    assert_type(get_names.refresh([1]), dict[int, str])
    assert_type(get_names.delete([1]), int)
    get_names.set({"1": "Ann"})  # type: ignore[dict-item]  # the items of the function, checked
    assert_type(get_names.invalidate_all(), None)

    assert_type(charge(1), str)
    assert_type(login(1), bool)
    charge("1")  # type: ignore[arg-type]  # the arguments of the function, checked
    assert_type(locks.lock("order:1", ttl=10), Lock)
    assert_type(locks.try_lock("order:1", ttl=10), Lock | None)
    assert_type(limiter.count(FixedWindow(calls=5, per=60), "login:1"), RateLimitState | None)

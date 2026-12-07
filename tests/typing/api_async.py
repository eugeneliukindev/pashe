"""What the type checkers see of the async API: read by mypy and pyright, never run."""

from __future__ import annotations

from typing import assert_type

from pashe import (
    AsyncCache,
    AsyncCachedBatchFunction,
    AsyncCachedFunction,
    AsyncLocks,
    AsyncRateLimiter,
    AsyncValues,
)
from pashe.backends import AsyncMemoryBackend
from pashe.limits import FixedWindow, RateLimitState
from pashe.locks import AsyncLock

cache = AsyncCache(AsyncMemoryBackend())
locks = AsyncLocks(AsyncMemoryBackend())
limiter = AsyncRateLimiter(AsyncMemoryBackend())
names = cache.values("names", str, ttl=60)
values: AsyncValues[str] = names


class Users:
    @cache(ttl=60)
    async def name(self, user_id: int) -> str:
        return str(user_id)


unbound: AsyncCachedFunction[[Users, int], str] = Users.name
bound: AsyncCachedFunction[[int], str] = Users().name


@cache(ttl=60)
async def get_name(user_id: int) -> str:
    return str(user_id)


# the objects of the decorators, with the signature of the function, a method bound as a function would be
cached: AsyncCachedFunction[[int], str] = get_name


@cache.batch(ttl=60)
async def get_names(user_ids: list[int]) -> dict[int, str]:
    return {user_id: str(user_id) for user_id in user_ids}


batch: AsyncCachedBatchFunction[int, str] = get_names


@locks.locked(ttl=10)
async def charge(order_id: int) -> str:
    return str(order_id)


@limiter.limited(FixedWindow(calls=5, per=60), key="logins")
async def login(user_id: int) -> bool:
    return user_id > 0


async def load_name() -> str:
    return "Ann"


async def check() -> None:
    assert_type(await get_name(1), str)
    assert_type(await get_name.get(1), str | None)
    assert_type(await get_name.refresh(1), str)
    assert_type(await get_name.set("Ann", 1), None)
    assert_type(await get_name.delete(1), bool)
    assert_type(await get_name.invalidate_all(), None)
    await get_name("1")  # type: ignore[arg-type]  # the arguments of the function, checked

    assert_type(await Users().name(1), str)

    assert_type(await names.get_or_load("user:1", load_name), str)
    assert_type(await names.get("user:1"), str | None)
    assert_type(await names.get("user:1", 0), str | int)
    assert_type(await names.get_many(["user:1"]), dict[str, str])
    assert_type(await names.delete_many(["user:1"]), int)
    await names.set(1, "user:1")  # type: ignore[arg-type]  # the key comes first, then a value of the type

    assert_type(await get_names([1, 2]), dict[int, str])
    assert_type(await get_names.get([1]), dict[int, str])
    assert_type(await get_names.set({1: "Ann"}), None)
    assert_type(await get_names.refresh([1]), dict[int, str])
    assert_type(await get_names.delete([1]), int)
    await get_names.set({"1": "Ann"})  # type: ignore[dict-item]  # the items of the function, checked
    assert_type(await get_names.invalidate_all(), None)

    assert_type(await charge(1), str)
    assert_type(await login(1), bool)
    await charge("1")  # type: ignore[arg-type]  # the arguments of the function, checked
    assert_type(locks.lock("order:1", ttl=10), AsyncLock)
    assert_type(await locks.try_lock("order:1", ttl=10), AsyncLock | None)
    assert_type(await limiter.count(FixedWindow(calls=5, per=60), "login:1"), RateLimitState | None)


@cache(ttl=60)  # type: ignore[arg-type]  # the async cache refuses a sync function
def sync_name(user_id: int) -> str:
    return str(user_id)

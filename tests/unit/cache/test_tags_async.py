"""Tags of cached functions: an invalidation of a tag makes its results miss, hard or soft, in every process."""

from __future__ import annotations

import math
import warnings
from typing import TYPE_CHECKING, cast, override

import pytest

from pashe import AsyncCache
from pashe._internal.chance import RANDOM
from pashe.backends import AsyncMemoryBackend
from pashe.errors import EntryError, InvalidOptionsError, OneProcessWarning
from pashe.hooks import CacheStatus, Operation
from pashe.options import Invalidation, Stale
from tests.harness.helpers import AsyncFailingMemoryBackend, Clock, NewAsyncCache, RecordingHook, Source, asettled

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable


async def test_invalidating_a_tag_makes_its_results_load_again(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    source = Source()

    @cache(ttl=60, tags=["users"])
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)

    await cache.invalidate_tags("users")
    await get_user(1)

    assert source.calls == 2


async def test_invalidating_a_tag_leaves_the_results_of_other_tags(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    users, orders = Source(), Source()

    @cache(ttl=60, key="user:{user_id}", tags=["users"])
    async def get_user(user_id: int) -> dict[str, int]:
        return users(user_id)

    @cache(ttl=60, key="order:{user_id}", tags=["orders"])
    async def get_order(user_id: int) -> dict[str, int]:
        return orders(user_id)

    await get_user(1)
    await get_order(1)

    await cache.invalidate_tags("users")
    await get_user(1)
    await get_order(1)

    assert (users.calls, orders.calls) == (2, 1)


async def test_a_tag_of_yours_keeps_its_version_for_a_month_after_it_was_read(clock: Clock) -> None:
    backend = AsyncMemoryBackend(clock=clock)
    cache, source = AsyncCache(backend, clock=clock), Source()

    @cache(ttl=60, tags=["user:{user_id}"])
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)
    at_first = await backend.ttl("__tag:user:1")

    clock.now += 86_400 * 20
    RANDOM.seed(0)
    for _ in range(20_000):
        await get_user(1)
    renewed = await backend.ttl("__tag:user:1")
    clock.now += 86_400 * 31

    assert at_first == renewed == 86_400 * 30
    assert await backend.get("__tag:user:1") is None


async def test_the_versions_of_pashe_have_no_end() -> None:
    backend = AsyncMemoryBackend()
    cache, source = AsyncCache(backend), Source()

    @cache(ttl=60, tags=["users"])
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)

    versions = [key for key in backend._entries if key.startswith("__tag:__")]  # noqa: SLF001 - no call lists the keys
    ends = [await backend.ttl(version) for version in versions]

    assert ends == [math.inf, math.inf]


async def test_a_soft_invalidation_answers_stale_while_it_refreshes(
    new_async_cache: NewAsyncCache,
    clock: Clock,
) -> None:
    hook = RecordingHook()
    cache, source = new_async_cache(clock=clock, hooks=[hook]), Source()

    @cache(ttl=60, tags=["users"], stale=Stale(while_revalidate=600))
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)
    source.version = 2

    await cache.invalidate_tags("users", mode=Invalidation.SOFT)
    stale = await get_user(1)
    await asettled(cache)
    fresh = await get_user(1)

    assert stale == {"id": 1, "version": 1}
    assert fresh == {"id": 1, "version": 2}
    assert hook.statuses == [CacheStatus.MISS, CacheStatus.STALE_WHILE_REVALIDATE, CacheStatus.HIT]


async def test_a_soft_invalidation_of_a_result_with_no_stale_window_is_a_miss(
    new_async_cache: NewAsyncCache,
) -> None:
    cache, source = new_async_cache(), Source()

    @cache(ttl=60, tags=["users"])
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)

    await cache.invalidate_tags("users", mode=Invalidation.SOFT)
    await get_user(1)

    assert source.calls == 2


async def test_a_soft_invalidation_starts_the_stale_window_at_its_moment(
    new_async_cache: NewAsyncCache, clock: Clock
) -> None:
    cache, source = new_async_cache(clock=clock), Source()

    @cache(ttl=60, tags=["users"], stale=Stale(while_revalidate=10))
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)
    await cache.invalidate_tags("users", mode=Invalidation.SOFT)
    clock.now += 11

    await get_user(1)

    assert source.calls == 2


async def test_a_hard_invalidation_after_a_soft_one_is_a_miss(new_async_cache: NewAsyncCache) -> None:
    cache, source = new_async_cache(), Source()

    @cache(ttl=60, tags=["users"], stale=Stale(while_revalidate=600))
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)
    source.version = 2

    await cache.invalidate_tags("users", mode=Invalidation.SOFT)
    await cache.invalidate_tags("users")
    answer = await get_user(1)

    assert answer == {"id": 1, "version": 2}


async def test_a_soft_invalidate_all_leaves_every_result_stale(new_async_cache: NewAsyncCache) -> None:
    hook = RecordingHook()
    cache, source = new_async_cache(hooks=[hook]), Source()

    @cache(ttl=60, stale=Stale(while_revalidate=600))
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)

    await cache.invalidate_all(mode=Invalidation.SOFT)
    await get_user(1)
    await asettled(cache)

    assert hook.statuses == [CacheStatus.MISS, CacheStatus.STALE_WHILE_REVALIDATE]


async def test_a_soft_invalidate_all_of_a_function_leaves_its_results_stale(new_async_cache: NewAsyncCache) -> None:
    hook = RecordingHook()
    cache, source = new_async_cache(hooks=[hook]), Source()

    @cache(ttl=60, stale=Stale(while_revalidate=600))
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)

    await get_user.invalidate_all(mode=Invalidation.SOFT)
    await get_user(1)
    await asettled(cache)

    assert hook.statuses == [CacheStatus.MISS, CacheStatus.STALE_WHILE_REVALIDATE]


async def test_an_invalidation_mode_of_another_type_is_refused(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()

    with pytest.raises(TypeError, match="mode"):
        await cache.invalidate_tags("users", mode=cast("Invalidation", "soft"))  # the type it refuses


async def test_each_invalidation_gives_a_tag_another_version() -> None:
    backend = AsyncMemoryBackend()
    cache = AsyncCache(backend)

    versions: list[bytes | None] = []
    for _ in range(3):
        await cache.invalidate_tags("users")
        versions.append(await backend.get("__tag:users"))

    assert len(set(versions)) == 3
    assert {len(version) for version in versions if version is not None} == {16}


async def test_what_is_no_version_under_the_key_of_a_tag_is_an_error() -> None:
    backend = AsyncMemoryBackend()
    cache, source = AsyncCache(backend), Source()

    @cache(ttl=60, tags=["users"])
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await backend.set("__tag:users", b"4 2")

    with pytest.raises(EntryError, match="not letters and digits"):
        await get_user(1)


async def test_a_result_whose_version_ended_is_a_miss() -> None:
    backend = AsyncMemoryBackend()
    cache, source = AsyncCache(backend), Source()

    @cache(ttl=60, tags=["users"])
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)

    await backend.delete("__tag:users")
    await get_user(1)

    assert source.calls == 2


async def test_a_tag_template_names_a_tag_per_call(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    source = Source()

    @cache(ttl=60, tags=["user:{user_id}"])
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)
    await get_user(2)

    await cache.invalidate_tags("user:1")
    await get_user(1)
    await get_user(2)

    assert source.calls == 3


async def test_every_invalidation_of_a_tag_takes_effect(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    source = Source()

    @cache(ttl=60, tags=["users"])
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)
    await cache.invalidate_tags("users")
    await get_user(1)

    await cache.invalidate_tags("users")
    await get_user(1)

    assert source.calls == 3


async def test_a_tag_invalidated_before_any_result_still_caches(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    source = Source()

    @cache(ttl=60, tags=["users"])
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await cache.invalidate_tags("users")

    await get_user(1)
    await get_user(1)

    assert source.calls == 1


async def test_an_invalidation_reaches_every_process(new_async_cache: NewAsyncCache) -> None:
    reader, writer = new_async_cache(), new_async_cache()
    source = Source()

    @reader(ttl=60, tags=["users"])
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)

    await writer.invalidate_tags("users")
    await get_user(1)

    assert source.calls == 2


async def test_invalidates_drops_the_results_of_its_tags_after_a_write(new_async_cache: NewAsyncCache) -> None:
    cache, source = new_async_cache(), Source()

    @cache(ttl=60, tags=["user:{user_id}"])
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)
    await get_user(2)

    await _rename(cache)(1)
    await get_user(1)
    await get_user(2)

    assert source.calls == 3


async def test_invalidates_drops_them_after_a_write_that_raised_too(new_async_cache: NewAsyncCache) -> None:
    cache, source = new_async_cache(), Source()

    @cache(ttl=60, tags=["user:{user_id}"])
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)

    with pytest.raises(ValueError, match="half written"):
        await _rename(cache, ValueError("half written"))(1)
    await get_user(1)

    assert source.calls == 2


async def test_invalidates_hands_a_failing_backend_to_the_hooks_and_returns() -> None:
    hook = RecordingHook()
    backend = AsyncFailingMemoryBackend()
    rename = _rename(AsyncCache(backend, hooks=[hook]))
    backend.down = True

    await rename(1)

    assert [(event.operation, event.key) for event in hook.errors] == [(Operation.INVALIDATE, "user:1")]


async def test_a_soft_invalidation_that_loses_every_compare_and_set_is_a_hard_one() -> None:
    class Contended(AsyncMemoryBackend):
        @override
        async def set_if_equals(
            self,
            key: str,
            value: bytes,
            new_value: bytes,
            /,
            *,
            ttl: float | None = None,
        ) -> bool:
            return False

    with warnings.catch_warnings(action="ignore", category=OneProcessWarning):
        cache = AsyncCache(Contended())
    source = Source()

    @cache(ttl=60, tags=["users"], stale=Stale(while_revalidate=600))
    async def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    await get_user(1)

    await cache.invalidate_tags("users", mode=Invalidation.SOFT)
    await get_user(1)

    assert source.calls == 2


async def test_invalidates_refuses_a_template_of_no_parameter(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()

    async def rename(user_id: int) -> int:
        return user_id

    with pytest.raises(InvalidOptionsError, match=r"names \{team_id\}"):
        cache.invalidates(tags=["team:{team_id}"])(rename)


def _rename(cache: AsyncCache, error: Exception | None = None) -> Callable[[int], Awaitable[object]]:
    """Return a write of user_id that invalidates its tag, and raises error if one is given."""

    async def write(user_id: int) -> None:  # noqa: ARG001 - the tag is filled from it
        if error is not None:
            raise error

    return cache.invalidates(tags=["user:{user_id}"])(write)

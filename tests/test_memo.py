"""pashe.memo: the calls of one key in a block answer from the first one, in memory."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pashe
from tests.harness.helpers import Source, cached_function, call

if TYPE_CHECKING:
    from tests.harness.helpers import Side


async def test_a_call_in_a_memo_block_reads_the_backend_once(side: Side) -> None:
    backend = side.memory()
    source = Source()
    get_user = cached_function(side.new_cache(backend), source, ttl=60, key="user:{user_id}")

    with pashe.memo():
        await call(get_user, 1)
        await call(backend.clear)  # the backend loses it: the block still has it
        again = await call(get_user, 1)

    assert again == {"id": 1, "version": 1}
    assert source.calls == 1


async def test_a_set_in_a_memo_block_is_what_the_calls_after_it_get(side: Side) -> None:
    get_user = cached_function(side.new_cache(side.memory()), Source(), ttl=60)

    with pashe.memo():
        await call(get_user, 1)
        await call(get_user.set, {"id": 1, "version": 7}, 1)
        user = await call(get_user, 1)

    assert user == {"id": 1, "version": 7}


async def test_an_invalidation_in_a_memo_block_forgets_what_it_kept(side: Side) -> None:
    cache = side.new_cache(side.memory())
    source = Source()
    get_user = cached_function(cache, source, ttl=60, tags=["users"])

    with pashe.memo():
        await call(get_user, 1)
        await call(cache.invalidate_tags, "users")
        await call(get_user, 1)

    assert source.calls == 2


async def test_the_calls_after_a_memo_block_read_the_backend(side: Side) -> None:
    backend = side.memory()
    source = Source()
    get_user = cached_function(side.new_cache(backend), source, ttl=60)
    with pashe.memo():
        await call(get_user, 1)

    await call(backend.clear)
    await call(get_user, 1)

    assert source.calls == 2

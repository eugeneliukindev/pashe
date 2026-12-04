"""Digests in the keys and tags a cached function stores under, as its calls make them."""

from __future__ import annotations

from typing import TYPE_CHECKING

from tests.harness.helpers import RecordingHook
from tests.unit.cache.test_keys import _DIGEST_HEX, _SECRET, _Color

if TYPE_CHECKING:
    from tests.harness.helpers import NewAsyncCache


async def test_equal_values_give_equal_digests(new_async_cache: NewAsyncCache) -> None:
    hook = RecordingHook()
    cache = new_async_cache(hooks=[hook])
    loads: list[object] = []

    async def search(filters: dict[str, object]) -> int:
        loads.append(filters)
        return len(loads)

    cached = cache(ttl=60, key="search:{filters:blake2b}")(search)
    assert await cached({"color": "red", "size": 3}) == 1
    assert await cached({"size": 3, "color": "red"}) == 1
    assert await cached({"size": 4, "color": "red"}) == 2
    prefix, digest = hook.events[0].key.split(":")
    assert prefix == "search"
    assert len(digest) == _DIGEST_HEX
    assert int(digest, 16) >= 0


async def test_a_hashed_tag_is_made_by_cache_key(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache(hmac_key=_SECRET)
    loads: list[str] = []

    async def get_user(email: str) -> int:
        loads.append(email)
        return len(loads)

    cached = cache(ttl=60, key="user:{email:hmac}", tags=["user:{email:hmac}"])(get_user)
    assert await cached("ada@example.com") == 1
    await cache.invalidate_tags(cache.format("user:{email:hmac}", email="ada@example.com"))
    assert await cached("ada@example.com") == 2
    assert await cached.delete("ada@example.com")


async def test_the_keys_and_tags_are_the_format_in_backends(new_async_cache: NewAsyncCache) -> None:
    """After the release these keys lie in backends: a change of one makes every result under it a miss."""
    hook = RecordingHook()
    cache = new_async_cache(hooks=[hook])

    async def by_default(user_id: int, name: str, color: _Color) -> str:
        return f"{user_id} {name} {color}"

    async def by_digest(user_id: int, filters: dict[str, int]) -> str:
        return f"{user_id} {filters}"

    by_default.__qualname__ = "get_user"
    users = cache.values("users", int, ttl=60)

    await cache(ttl=60)(by_default)(1, "Ann", _Color.RED)
    await cache(ttl=60, key="s:{filters:blake2b}", tags=["u:{user_id}"])(by_digest)(1, {"a": 1})
    await users.get("1")

    assert [(event.key, event.tags) for event in hook.events] == [
        (f"{__name__}.get_user:user_id=1:name='Ann':color=_Color.RED", ()),
        ("s:2c6b113b8dd15ffbded9860b43eb0c6c", ("u:1",)),
        ("users:1", ()),
    ]

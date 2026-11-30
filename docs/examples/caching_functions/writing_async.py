from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend

cache = AsyncCache(AsyncMemoryBackend())
names = {1: "Ann", 2: "Bob"}  # your database


@cache(ttl=60, key="user:{user_id}", tags=["users"])
async def get_name(user_id: int) -> str:
    return names[user_id]


async def main() -> None:
    assert await get_name.get(1) is None  # nothing stored yet, and get loads nothing
    assert await get_name(1) == "Ann"  # loaded and stored

    await get_name.set("Ada", 1)  # you know the new result: it replaces the stored one
    assert await get_name(1) == "Ada"

    assert await get_name.refresh(1) == "Ann"  # loaded now, and stored

    assert await get_name.delete(1)  # one result: its entry is removed, True if there was one
    assert await get_name.get(1) is None

    await get_name(1)
    names[1] = "Grace"
    await cache.invalidate_tags("users")  # old, and answers no more
    assert await get_name(1) == "Grace"  # loaded

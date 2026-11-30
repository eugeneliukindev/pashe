import functools
from typing import TypedDict

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend

cache = AsyncCache(AsyncMemoryBackend())


class User(TypedDict):
    id: int
    name: str


users = cache.values("users", User, ttl=60, tags=["users", "user:{key}"])  # once: its calls share their loads


async def load_user(user_id: int) -> User:
    return User(id=user_id, name="Ada")  # your database


async def show_user(user_id: int) -> User:
    return await users.get_or_load(str(user_id), functools.partial(load_user, user_id))


async def main() -> None:
    assert await show_user(1) == User(id=1, name="Ada")

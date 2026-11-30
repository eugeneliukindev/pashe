import functools
from typing import TypedDict

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend

cache = AsyncCache(AsyncMemoryBackend())


class User(TypedDict):
    id: int
    name: str


users = cache.entries("users", User, ttl=60)  # once, as a decorator: its calls share their loads


async def load_user(user_id: int) -> User:
    return User(id=user_id, name="Ada")  # your database


async def show_user(user_id: int) -> User:
    key = f"user:{user_id}"
    return await users.get_or_load(key, functools.partial(load_user, user_id), tags=[key])


async def main() -> None:
    assert await show_user(1) == User(id=1, name="Ada")

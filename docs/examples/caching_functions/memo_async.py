# --8<-- [start:show]
from typing import TypedDict

import pashe
from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend

cache = AsyncCache(AsyncMemoryBackend())


class User(TypedDict):
    id: int
    name: str


@cache(ttl=60, key="user:{user_id}")
async def get_user(user_id: int) -> User:
    return User(id=user_id, name="Ada")  # your database


async def can_edit(user_id: int) -> bool:
    return (await get_user(user_id))["name"] == "Ada"  # reads the user again


async def show_profile(user_id: int) -> str:
    with pashe.memo():  # around one request
        user = await get_user(user_id)  # reads the backend
        editable = await can_edit(user_id)  # the same key: from memory
    return f"{user['name']}, editable: {editable}"


# --8<-- [end:show]
async def main() -> None:
    await show_profile(1)

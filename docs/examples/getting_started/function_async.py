from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend

cache = AsyncCache(AsyncMemoryBackend(), prefix="app:")  # or over Redis, as in A cache above


async def load_user(user_id: int) -> dict[str, str]:
    return {"id": str(user_id), "name": "Ann"}  # your query to the database


@cache(ttl=300, key="user:{user_id}")
async def get_user(user_id: int) -> dict[str, str]:
    return await load_user(user_id)


async def main() -> None:
    await get_user(1)
    await get_user(1)

    user = {"id": "1", "name": "Ada"}
    await get_user.refresh(1)  # refresh and store, whatever is stored
    await get_user.set(user, 1)  # store a value as the result of get_user(1), as right after saving it
    await get_user.delete(1)  # drop the stored result
    assert await get_user.get(1) is None

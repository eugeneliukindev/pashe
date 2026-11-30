import os

from redis.asyncio import Redis

from pashe import AsyncCache
from pashe.contrib.redis import AsyncRedisBackend

cache = AsyncCache(AsyncRedisBackend(Redis.from_url(os.environ["REDIS_URL"])))


@cache(ttl=600, tags=["users", "user:{user_id}", "team:{team_id}"])
async def get_member(user_id: int, team_id: int) -> dict[str, int]:
    return {"user": user_id, "team": team_id}


async def main() -> None:
    await get_member(1, team_id=7)
    await get_member(2, team_id=7)

    await cache.invalidate_tags("user:1")  # get_member(1, ...) refreshes, get_member(2, ...) does not
    await cache.invalidate_tags("team:7")  # both refresh
    await cache.invalidate_tags("users")  # every result of every member refreshes
    assert await get_member.get(1, team_id=7) is None

# region imports and a partner

import redis.asyncio

from pashe import AsyncCache
from pashe.contrib.redis import AsyncRedisBackend

rates = {"EUR": 0.92, "GBP": 0.79}


async def ask_partner(path):
    if not rates:
        raise ConnectionError("the partner is down")
    if path == "/token":
        return {"value": "secret", "expires_in": 3600}
    return rates.get(path.removeprefix("/rates/"))


# endregion

cache = AsyncCache(
    AsyncRedisBackend(redis.asyncio.Redis.from_url("redis://localhost:6379"))
)  # every process of every machine


@cache(ttl=lambda token: token["expires_in"] - 60, key="payments:token")
async def get_token() -> dict:
    return await ask_partner("/token")

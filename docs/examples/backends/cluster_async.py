from redis.asyncio.cluster import RedisCluster

from pashe.contrib.redis import AsyncRedisBackend


async def connect() -> AsyncRedisBackend:  # a cluster client meets its nodes when it is made
    backend = AsyncRedisBackend(RedisCluster.from_url("redis://node-1:7000"))
    return backend

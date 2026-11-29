# --8<-- [start:show]
from redis.asyncio import Redis

from pashe.contrib.redis import AsyncRedisPubSubBus

bus = AsyncRedisPubSubBus(Redis.from_url("redis://localhost:6379/0"))  # the channel of the near caches


async def after_import(user_ids: list[int]) -> None:
    """A worker wrote these users to Redis past every near cache."""
    await bus.publish([f"app:user:{user_id}" for user_id in user_ids])  # as Redis keeps them: with the prefix


async def after_cleanup() -> None:
    """Keys were deleted by hand, such as with FLUSHDB."""
    await bus.publish(None)  # every copy of every near cache goes


# --8<-- [end:show]

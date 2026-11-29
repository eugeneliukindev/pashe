# --8<-- [start:show]
from redis import Redis

from pashe.contrib.redis import RedisPubSubBus

bus = RedisPubSubBus(Redis.from_url("redis://localhost:6379/0"))  # the channel of the near caches


def after_import(user_ids: list[int]) -> None:
    """A worker wrote these users to Redis past every near cache."""
    bus.publish([f"app:user:{user_id}" for user_id in user_ids])  # as Redis keeps them: with the prefix


def after_cleanup() -> None:
    """Keys were deleted by hand, such as with FLUSHDB."""
    bus.publish(None)  # every copy of every near cache goes


# --8<-- [end:show]

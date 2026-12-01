from redis import Redis

from pashe import Cache
from pashe.backends import MemoryBackend, NearCacheBackend
from pashe.contrib.redis import RedisBackend, RedisPubSubBus
from pashe.options import Invalidation

client = Redis.from_url("redis://localhost:6379")
backend = NearCacheBackend(
    MemoryBackend(max_entries=1000),  # the copies of this process
    RedisBackend(client),  # the entries of every process
    invalidation=Invalidation(RedisPubSubBus(client)),  # tells every process which keys changed
)
cache = Cache(backend)

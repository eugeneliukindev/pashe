from redis import Redis

from pashe import Cache
from pashe.backends import MemoryBackend, NearCacheBackend
from pashe.breakers import CircuitBreaker
from pashe.contrib.redis import RedisBackend, RedisPubSubBus
from pashe.options import Invalidation

client = Redis.from_url("redis://localhost:6379")
breaker = CircuitBreaker()
backend = NearCacheBackend(
    MemoryBackend(max_entries=1000),
    RedisBackend(client, breaker=breaker),
    invalidation=Invalidation(RedisPubSubBus(client, breaker=breaker)),  # the same one
)
cache = Cache(backend)

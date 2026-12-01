from redis import Redis

from pashe import Cache
from pashe.backends import MemoryBackend, NearCacheBackend
from pashe.contrib.opentelemetry import OtelMetricsHook
from pashe.contrib.redis import RedisBackend, RedisPubSubBus
from pashe.options import Invalidation

metrics = OtelMetricsHook()
client = Redis.from_url("redis://localhost:6379/0")
backend = NearCacheBackend(
    MemoryBackend(max_entries=1000),
    RedisBackend(client),
    invalidation=Invalidation(RedisPubSubBus(client)),
    hooks=[metrics],  # the keys its copies answered, when it dropped every copy, and an error of its bus
)
cache = Cache(backend, hooks=[metrics])

from redis.asyncio import Redis

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend, AsyncNearCacheBackend
from pashe.contrib.opentelemetry import OpenTelemetryMetricsHook
from pashe.contrib.redis import AsyncRedisBackend

metrics = OpenTelemetryMetricsHook()  # the meter "pashe" of the global provider
shared = AsyncRedisBackend(Redis.from_url("redis://localhost:6379/0", socket_timeout=1))
near = AsyncNearCacheBackend(AsyncMemoryBackend(), shared, hooks=[metrics])  # its reads too
cache = AsyncCache(near, hooks=[metrics])

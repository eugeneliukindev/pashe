from redis.asyncio import Redis

from pashe import AsyncCache
from pashe.contrib.opentelemetry import OpenTelemetrySpanEventsHook
from pashe.contrib.redis import AsyncRedisBackend

backend = AsyncRedisBackend(Redis.from_url("redis://localhost:6379/0", socket_timeout=1))
cache = AsyncCache(backend, hooks=[OpenTelemetrySpanEventsHook()])  # every call is an event of the current span

from redis import Redis

from pashe import Cache
from pashe.contrib.opentelemetry import OpenTelemetrySpanEventsHook
from pashe.contrib.redis import RedisBackend

backend = RedisBackend(Redis.from_url("redis://localhost:6379/0", socket_timeout=1))
cache = Cache(backend, hooks=[OpenTelemetrySpanEventsHook()])  # every call is an event of the current span

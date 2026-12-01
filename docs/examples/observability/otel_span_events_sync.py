from redis import Redis

from pashe import Cache
from pashe.contrib.opentelemetry import OtelSpanEventsHook
from pashe.contrib.redis import RedisBackend

backend = RedisBackend(Redis.from_url("redis://localhost:6379/0", socket_timeout=1))
cache = Cache(backend, hooks=[OtelSpanEventsHook()])  # every call is an event of the current span

from redis import Redis

from pashe import Cache
from pashe.backends import MemoryBackend, NearCacheBackend
from pashe.contrib.opentelemetry import OpenTelemetryMetricsHook
from pashe.contrib.redis import RedisBackend

metrics = OpenTelemetryMetricsHook()  # the meter "pashe" of the global provider
shared = RedisBackend(Redis.from_url("redis://localhost:6379/0", socket_timeout=1))
near = NearCacheBackend(MemoryBackend(), shared, hooks=[metrics])  # its reads too
cache = Cache(near, hooks=[metrics])

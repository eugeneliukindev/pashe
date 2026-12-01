import queue

from redis import Redis

from pashe import Cache
from pashe.backends import MemoryBackend, NearCacheBackend
from pashe.buses import InvalidationBus
from pashe.contrib.redis import RedisBackend
from pashe.options import Invalidation


class MyBus(InvalidationBus):
    def __init__(self):
        self.messages = queue.Queue()  # your transport: NATS, Kafka

    def publish(self, keys, /):
        self.messages.put(None if keys is None else list(keys))  # None: every key

    def subscribe(self):
        yield None  # what came before was not heard: drop every copy
        while True:
            try:
                yield self.messages.get(timeout=1)
            except queue.Empty:
                yield []  # at least once a second, so the near cache can stop


client = Redis.from_url("redis://localhost:6379")
backend = NearCacheBackend(
    MemoryBackend(max_entries=1000),
    RedisBackend(client),
    invalidation=Invalidation(MyBus()),
)
cache = Cache(backend)

from redis import Redis
from redis.backoff import NoBackoff
from redis.retry import Retry

from pashe import Cache
from pashe.contrib.redis import RedisBackend
from pashe.errors import BackendError

client = Redis(host="127.0.0.1", port=1, socket_timeout=0.2, retry=Retry(NoBackoff(), retries=0))  # nothing is there
cache = Cache(RedisBackend(client))

try:
    cache.invalidate_tags("user:1")
except BackendError as error:
    print(error)

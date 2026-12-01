from redis import Redis

from pashe.contrib.redis import RedisBackend
from pashe.errors import InvalidOptionsError

try:
    RedisBackend(Redis(socket_timeout=None))  # works: socket_timeout=1
except InvalidOptionsError as error:
    assert "with socket_timeout" in str(error)

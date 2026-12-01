from redis import Redis

from pashe.contrib.redis import RedisBackend
from pashe.errors import InvalidOptionsError

try:
    RedisBackend(Redis(decode_responses=True, socket_timeout=1))  # works without decode_responses
except InvalidOptionsError as error:
    assert "without decode_responses" in str(error)

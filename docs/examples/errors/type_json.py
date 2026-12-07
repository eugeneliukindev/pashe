from dataclasses import dataclass

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.errors import InvalidOptionsError


cache = Cache(MemoryBackend())


@dataclass
class User:
    id: int


try:

    @cache(ttl=60, key="user:{user_id}")  # works with Cache(..., codec=MsgspecJSONCodec())
    def get_user(user_id: int) -> User:
        return User(user_id)
except InvalidOptionsError as error:
    assert "JSONCodec reads User back as another type" in str(error)

from dataclasses import dataclass

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.errors import InvalidOptionsError


@dataclass
class User:
    id: int


cache = Cache(MemoryBackend())

try:

    @cache(ttl=60, key="user:{user_id}")  # works with Cache(..., codec=MsgspecJsonCodec())
    def get_user(user_id: int) -> User:
        return User(user_id)
except InvalidOptionsError as error:
    assert "JsonCodec reads User back as another type" in str(error)

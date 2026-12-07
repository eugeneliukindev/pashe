from dataclasses import dataclass

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.contrib.msgspec import MsgspecJSONCodec


cache = Cache(MemoryBackend(), codec=MsgspecJSONCodec())


@dataclass
class User:
    id: int
    name: str


@cache(ttl=60, key="user:{user_id}")
def get_user(user_id: int) -> User:
    return User(user_id, "Ada")

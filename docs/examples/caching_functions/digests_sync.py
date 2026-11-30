import dataclasses

from pashe import Cache
from pashe.backends import MemoryBackend

cache = Cache(MemoryBackend(), key_secret="a secret of sixteen bytes or more")


@dataclasses.dataclass
class Filters:
    category: str
    colors: set[str]


@cache(ttl=60, key="search:{filters:blake2b}")
def search(filters: Filters) -> list[int]:
    return [1, 2, 3]


@cache(ttl=300, key="user:{email:hmac}")
def get_user(email: str) -> dict[str, str]:
    return {"email": email}


def main() -> None:
    search(Filters("coffee", {"red", "blue"}))
    get_user("ada@example.com")
    cache.fill("user:{email:hmac}", email="ada@example.com")  # the key of that call, to find it

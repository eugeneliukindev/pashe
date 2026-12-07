from pashe import Cache
from pashe.backends import MemoryBackend

names = {1: "Ada"}


first = Cache(MemoryBackend())  # process 1: its own memory
second = Cache(MemoryBackend())  # process 2: its own memory


def cached(cache: Cache):  # the same code, run by each process
    @cache(ttl=300, key="name:{user_id}", tags=["user:{user_id}"])
    def get_name(user_id: int) -> str:
        return names[user_id]

    return get_name

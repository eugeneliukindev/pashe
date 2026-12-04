from pashe import Cache
from pashe.backends import MemoryBackend

cache = Cache(MemoryBackend())


@cache(ttl=60)
def search(filters: dict) -> list:
    return []


try:
    search({"color": "red"})
except TypeError as error:
    assert "argument 'filters' is a dict: pass key= with a template" in str(error)

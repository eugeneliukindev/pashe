from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.errors import ClosedError

with Cache(MemoryBackend()) as cache:
    cache.ping()
try:
    cache.ping()  # after the block: closed
except ClosedError as error:
    assert str(error) == "Cache is closed: a closed one opens no more, make a new one"

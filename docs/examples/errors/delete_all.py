from pashe import Cache
from pashe.backends import MemcachedBackend

cache = Cache(MemcachedBackend("localhost"))

try:
    cache.delete_all()  # works: cache.invalidate_all()
except TypeError as error:
    assert "cannot find its keys" in str(error)

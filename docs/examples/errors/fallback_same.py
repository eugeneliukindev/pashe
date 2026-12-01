from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.errors import InvalidOptionsError
from pashe.options import Fallback

backend = MemoryBackend()

try:
    Cache(backend, fallback=Fallback(backend))  # works: Fallback(MemoryBackend())
except InvalidOptionsError as error:
    assert "it fails with it, so give it one of its own" in str(error)

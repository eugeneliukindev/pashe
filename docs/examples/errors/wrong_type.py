from pashe.backends import MemoryBackend
from pashe.errors import EntryTypeError

backend = MemoryBackend()
backend.set("visits", b"ada")

try:
    backend.incr("visits", 1)
except EntryTypeError as error:
    print(error)

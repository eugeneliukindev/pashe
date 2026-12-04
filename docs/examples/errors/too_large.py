from pashe.backends import MemoryBackend
from pashe.errors import EntryTooLargeError

backend = MemoryBackend(max_bytes=10)

try:
    backend.set("user:1", b"a value of more than ten bytes")
except EntryTooLargeError as error:
    print(error)

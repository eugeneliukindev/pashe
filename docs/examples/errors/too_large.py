from pashe.backends import MemoryBackend
from pashe.errors import ValueTooLargeError

backend = MemoryBackend(max_bytes=10)

try:
    backend.set("user:1", b"a value of more than ten bytes")
except ValueTooLargeError as error:
    print(error)

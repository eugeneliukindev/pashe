from pashe.backends import MemoryBackend
from pashe.errors import WrongTypeError

backend = MemoryBackend()
backend.set("visits", b"ada")

try:
    backend.incr("visits", 1)
except WrongTypeError as error:
    print(error)

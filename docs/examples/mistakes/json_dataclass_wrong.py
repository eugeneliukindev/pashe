from dataclasses import dataclass

from pashe import Cache
from pashe.backends import MemoryBackend


cache = Cache(MemoryBackend())  # the default codec, JSONCodec


@dataclass
class User:
    id: int
    name: str

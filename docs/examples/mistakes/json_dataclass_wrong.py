from dataclasses import dataclass

from pashe import Cache
from pashe.backends import MemoryBackend


@dataclass
class User:
    id: int
    name: str


cache = Cache(MemoryBackend())  # the default codec, JSONCodec

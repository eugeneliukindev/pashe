import os
import time

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.codecs import JsonCodec
from pashe.compressors import GzipCompressor
from pashe.hooks import LoggingHook
from pashe.options import Fallback

cache = Cache(
    MemoryBackend(),  # (1)!
    prefix="shop:",  # (2)!
    codec=JsonCodec(),  # (3)!
    hooks=[LoggingHook()],  # (4)!
    fallback=Fallback(MemoryBackend(max_entries=1000), ttl=30),  # (5)!
    compressor=GzipCompressor(min_bytes=1024),  # (6)!
    key_secret=os.environ["CACHE_SECRET"],  # (7)!
    clock=time.time,  # (8)!
)

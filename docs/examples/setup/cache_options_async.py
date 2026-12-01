import os
import time

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.codecs import JsonCodec
from pashe.compressors import GzipCompressor
from pashe.hooks import LoggingHook
from pashe.options import Fallback

cache = AsyncCache(
    AsyncMemoryBackend(),  # (1)!
    prefix="shop:",  # (2)!
    codec=JsonCodec(),  # (3)!
    hooks=[LoggingHook()],  # (4)!
    fallback=Fallback(AsyncMemoryBackend(max_entries=1000), ttl=30),  # (5)!
    compressor=GzipCompressor(min_bytes=1024),  # (6)!
    key_secret=os.environ["CACHE_SECRET"],  # (7)!
    clock=time.time,  # (8)!
)

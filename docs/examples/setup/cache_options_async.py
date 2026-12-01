import os
import time

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.codecs import JsonCodec
from pashe.compressors import GzipCompressor
from pashe.contrib.cryptography import AESCipher
from pashe.hooks import LoggingHook
from pashe.options import Fallback

cache = AsyncCache(
    AsyncMemoryBackend(),  # (1)!
    prefix="shop:",  # (2)!
    codec=JsonCodec(),  # (3)!
    compressor=GzipCompressor(min_bytes=1024),  # (4)!
    cipher=AESCipher(secret=os.environ["CACHE_SECRET"]),  # (5)!
    hooks=[LoggingHook()],  # (6)!
    fallback=Fallback(AsyncMemoryBackend(max_entries=1000), ttl=30),  # (7)!
    key_secret=os.environ["CACHE_SECRET"],  # (8)!
    clock=time.time,  # (9)!
)

# --8<-- [start:show]
import os
import time

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.codecs import JsonCodec
from pashe.compressors import GzipCompressor
from pashe.hooks import LoggingHook
from pashe.options import Fallback

cache = AsyncCache(
    AsyncMemoryBackend(),  # where the entries live: a RedisBackend in production
    prefix="shop:",  # goes before every key, so services can share one Redis
    codec=JsonCodec(),  # how a result becomes bytes and back
    hooks=[LoggingHook()],  # who hears how calls went, and of the errors worked around
    fallback=Fallback(AsyncMemoryBackend(max_entries=1000), ttl=30),  # where results go while the backend fails
    compressor=GzipCompressor(min_bytes=1024),  # shrinks a payload of 1 KB or more
    key_secret=os.environ["CACHE_SECRET"],  # the secret of {email:hmac} in keys and tags
    clock=time.time,  # seconds of the Unix time: a fake one in tests
)
# --8<-- [end:show]

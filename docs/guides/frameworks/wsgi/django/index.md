# Django

pashe works under the cache of Django, which sessions, `cache_page` and template fragments use, and
drops the results of your cached functions when a row changes.

!!! abstract "API Reference"

    [`PasheCache`][pashe.contrib.django.PasheCache]

## `PasheCache`

Give Django a pashe cache of its own, and its cache works as every pashe cache does: your hooks
count its calls, a fallback answers while Redis is down, and a breaker skips a backend that's down.
Build it in code, as everywhere in pashe, and let the settings name it:

```python
# shop/caching.py
import os

import redis

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.codecs import PickleCodec
from pashe.contrib.prometheus import PrometheusMetricsHook
from pashe.contrib.redis import RedisBackend
from pashe.hooks import LoggingHook
from pashe.options import Fallback
from pashe.wsgi import CacheHeadersHook

headers = CacheHeadersHook()  # the HTTP headers of the responses, as HTTP caching headers shows
metrics = PrometheusMetricsHook()
backend = RedisBackend(redis.Redis.from_url(os.environ["REDIS_URL"]))
cache = Cache(backend, prefix="shop:", hooks=[headers, metrics])  # your cached functions
django_cache = Cache(
    backend,
    prefix="django:",
    codec=PickleCodec(secret=os.environ["CACHE_SECRET"]),  # Django keeps any object: sessions, pages
    hooks=[LoggingHook(), metrics],
    fallback=Fallback(MemoryBackend()),  # sessions go on while Redis is down
)
```

```python
# settings.py
CACHES = {
    "default": {
        "BACKEND": "pashe.contrib.django.PasheCache",
        "TIMEOUT": 300,
        "OPTIONS": {"CACHE": "shop.caching.django_cache"},  # the dotted path of the pashe cache
    },
}
```

### What it serves

`django.core.cache.cache`, sessions with
`SESSION_ENGINE = "django.contrib.sessions.backends.cache"`, `@cache_page` and `{% cache %}` keep
their values as entries of `django_cache`. `TIMEOUT`, `KEY_PREFIX`, `VERSION` and `KEY_FUNCTION`
work as Django says.

### Methods

Underneath it's [values](../../../cache/values/index.md), and every method of Django
maps to one of theirs:

| Django | [`Values`][pashe.Values] |
| --- | --- |
| `get(key)`, `get_many(keys)` | `get`, `get_many` |
| `set(key, value, timeout=30)`, `set_many` | `set`, `set_many` with `ttl=30` |
| `add(key, value)` | `add`: of two processes, one adds |
| `touch(key, timeout)` | `touch` |
| `delete(key)` | `delete` |
| `clear()` | `invalidate_all`: every value of Django a miss at once, with no scan, memcached too |
| `timeout=0` | the value expires at once, so `set` deletes it |
| `timeout=None` | "never expires": kept for a year, as an entry of pashe has a TTL |
| `close()` | nothing: Django calls it after every request, and the cache stays open |

A cached `None` comes back as `None`, not as the default: it's no miss.

!!! warning "A cache of its own, without `CacheHeadersHook`"

    `CacheHeadersHook` counts every call of its cache as a part of the response. On the cache of
    Django, a page that reads its session would come out with `max-age`, and a CDN could keep it.
    So give Django its own cache, as above, with the hooks of metrics and logs but not that one.

### `OPTIONS`

[`OPTIONS`][pashe.contrib.django.PasheCache] take `CACHE`, a `Cache` or its dotted path, and `NAME`,
what your hooks name its values
by and what `clear()` makes misses, `"django"` by default. An `AsyncCache` is refused: the cache
of Django is sync, and its `aget` and the other async methods run the sync ones in a thread.

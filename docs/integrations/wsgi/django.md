# Django

```python
from pashe.contrib.django import PasheCache
```

[`PasheCache`][pashe.contrib.django.PasheCache] puts pashe under the cache of Django, which sessions,
`cache_page` and template fragments use. pashe also drops the results of your cached functions when a row changes.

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
from pashe.web import CacheHeadersHook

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

Underneath it's [values](../../concepts/cache/values.md), and every method of Django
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

[`OPTIONS`][pashe.contrib.django.PasheCache] take `CACHE`, a `Cache` or its dotted path, and `VALUES_NAME`, the name
of the [values](../../concepts/cache/values.md) it keeps: what your hooks name them by and what `clear()` makes misses,
`"django"` by default. An `AsyncCache` is refused: the cache
of Django is sync, and its `aget` and the other async methods run the sync ones in a thread.

## Invalidation

Your cached functions carry tags, as in [tags](../../concepts/cache/tags.md#basic-usage). Say the shop has a model,
a cached function that reads it, and a function that writes it.

```python
# shop/models.py
from django.db import models

class Product(models.Model):
    name = models.CharField(max_length=100)
    reviewed = models.BooleanField(default=False)
```

```python hl_lines="17-20"
# shop/products.py
import functools

from django.db import transaction

from shop.caching import cache
from shop.models import Product

@cache(ttl=60, key="product:{product_id}", tags=["product:{product_id}"])
def get_product_name(product_id: int) -> str:
    return Product.objects.get(pk=product_id).name

def rename(product_id: int, name: str) -> None:
    Product.objects.filter(pk=product_id).update(name=name)
    transaction.on_commit(
        functools.partial(cache.invalidate_tags, f"product:{product_id}", "products"),
        robust=True,  # an error of the backend is logged: the commit is done
    )
```

The commit isn't in `rename`: a view calls it inside its transaction, with other writes, and
commits at its end, as every view does with `ATOMIC_REQUESTS`:

```python hl_lines="9"
# shop/views.py
from django.db import transaction
from django.http import HTTPRequest, HTTPResponse

from shop.models import Product
from shop.products import rename

@transaction.atomic  # commits at the end of the view, not in rename
def rename_product(request: HTTPRequest, product_id: int) -> HTTPResponse:
    rename(product_id, request.POST["name"])
    Product.objects.filter(pk=product_id).update(reviewed=False)
    return HTTPResponse(status=204)
```

### `on_commit`

`rename` can't invalidate when it returns: a read between the invalidation and the commit
would load the old name and store it again, for its whole TTL. `transaction.on_commit` of Django
runs the invalidation once the view commits, and `get_product_name(1)` refreshes then. Django runs it:

- inside `transaction.atomic()`, after the outermost block commits, so no call loads the old row
  between the invalidation and the commit;
- after a rollback, never, and after a rollback of a savepoint, never for the writes inside it;
- with no transaction, at once.

### Bulk writes

The tags come from the function, not from the rows, so `update()`, `bulk_create()` and raw SQL
invalidate too. With `robust=True`, an error of the backend is logged by Django: the commit is
done, and the results stay until their TTL ends.

### Async views

An async view runs the write in a thread, as Django runs transactions in sync code:
`await sync_to_async(rename)(1, "Kettle")`.

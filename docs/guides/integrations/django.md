# Django

You have a Django project, and you want pashe under it: under the cache that sessions, `cache_page`
and template fragments use, and your cached functions dropped when a row changes. Let's set it up.

## The cache of Django

Give Django a pashe cache of its own, and its cache works as every pashe cache does: your hooks
count its calls, a fallback answers while Redis is down, and a breaker skips a backend that's down.
Build it in code, as everywhere in pashe, and let the settings name it:

```python
# shop/caching.py
from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.codecs import PickleCodec
from pashe.contrib.redis import RedisBackend
from pashe.hooks import LoggingHook
from pashe.options import Fallback

backend = RedisBackend(redis.Redis.from_url(env("REDIS_URL")))
cache = Cache(backend, prefix="shop:", hooks=[headers, metrics])  # your cached functions
django_cache = Cache(
    backend,
    prefix="django:",
    codec=PickleCodec(secret=env("CACHE_SECRET")),  # Django keeps any object: sessions, pages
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

That's it: `django.core.cache.cache`, sessions with
`SESSION_ENGINE = "django.contrib.sessions.backends.cache"`, `@cache_page` and `{% cache %}` keep
their values as entries of `django_cache`. `TIMEOUT`, `KEY_PREFIX`, `VERSION` and `KEY_FUNCTION`
work as Django says. Underneath it's [entries](../caching/entries.md), and every method of Django
maps to one of theirs:

| Django | [`Entries`][pashe.Entries] |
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

`OPTIONS` take `CACHE`, a `Cache` or its dotted path, and `NAME`, what your hooks name its values
by and what `clear()` makes misses, `"django"` by default. An `AsyncCache` is refused: the cache
of Django is sync, and its `aget` and the other async methods run the sync ones in a thread.

## Dropping results when a row changes

Your cached functions carry tags, as in [Tags](../invalidation/tags.md). Tell pashe which tags a
row's write invalidates, once, in the `ready()` of an app:

```python
# shop/apps.py
from django.apps import AppConfig

from pashe.contrib.django import invalidate_on_commit


class ShopConfig(AppConfig):
    name = "shop"

    def ready(self) -> None:
        from shop.caching import cache
        from shop.models import Product

        invalidate_on_commit(cache, Product, tags=["product:{instance.pk}", "products"])
```

Every `save()` and `delete()` of a `Product` fills the templates from the instance and
invalidates the tags after the transaction commits:

- inside `transaction.atomic()`, after the outermost block commits, so no call loads the old row
  between the invalidation and the commit;
- after a rollback, never, and after a rollback of a savepoint, never for the writes inside it;
- with no transaction, at once.

An error of the backend then is logged by Django, as of every `on_commit` callback with
`robust=True`: the commit is done, and the results stay until their TTL ends.

!!! warning "Writes that send no signal"

    `QuerySet.update()`, `bulk_create()`, `bulk_update()` and raw SQL send no `post_save`. After
    them, invalidate yourself:
    `transaction.on_commit(functools.partial(cache.invalidate_tags, "products"))`.

## Recap

- `"BACKEND": "pashe.contrib.django.PasheCache"` with `"OPTIONS": {"CACHE": "..."}`: Django's
  cache works as a pashe cache, hooks and fallback included.
- `invalidate_on_commit(cache, Model, tags=[...])` in `ready()`: a row's write drops its results
  after the commit.

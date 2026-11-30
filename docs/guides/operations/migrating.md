# Migrating from cashews and aiocache

Coming from cashews or aiocache? This page maps what you use there to what pashe calls it, and
lists the differences that bite during a move. The tables follow cashews 7.6.0 and aiocache
0.12.3, the versions [the comparison](../../deep-dive/comparison.md) covers.

## Move from cashews

| In cashews | In pashe | Guide |
| --- | --- | --- |
| `cache.setup("mem://")`, `"redis://..."` | [`Cache`][pashe.Cache] over a [`MemoryBackend`][pashe.backends.MemoryBackend] or a [`RedisBackend`][pashe.contrib.redis.RedisBackend] | [Backends](../backends/index.md) |
| `cache.setup("disk://")` | [`SQLiteBackend`][pashe.backends.SQLiteBackend], the closest: it's on disk too, but it isn't diskcache | [SQLiteBackend](../backends/sqlite.md) |
| `@cache(ttl=...)` | [`@cache(ttl=...)`][pashe.Cache.__call__] | [Cached function](../cache/function.md) |
| `key="user:{user_id}"` | [`key`][pashe.Cache.__call__(key)], the same braces | [key](../cache/key/index.md) |
| `prefix=` on each decorator | [`prefix`][pashe.Cache(prefix)], once for the whole cache | [key](../cache/key/index.md) |
| `@cache.early(early_ttl=...)` | [`refresh_early`][pashe.options.Stampede(refresh_early)] | [`refresh_early`](../options/stampede/refresh-early.md) |
| `@cache.soft(soft_ttl=...)`, `@cache.failover(exceptions=...)` | [`if_error`][pashe.options.Stale(if_error)] with [`if_error_on`][pashe.options.Stale(if_error_on)] | [`if_error`](../options/stale/if-error.md) |
| `@cache(lock=True)` | [`lock_for`][pashe.options.Stampede(lock_for)] | [`lock_for`](../options/stampede/lock-for.md) |
| concurrent calls of one key share a task | [`share_loads`][pashe.options.Stampede(share_loads)], on by default | [`share_loads`](../options/stampede/share-loads.md) |
| `@cache.locked(...)` | [`Locks.lock`][pashe.Locks.lock] | [Locks](../locks/index.md) |
| `tags=[...]` and `cache.delete_tags(...)` | [`tags`][pashe.Cache.__call__(tags)] and [`invalidate_tags`][pashe.Cache.invalidate_tags] | [tags](../cache/invalidation/tags.md) |
| `@cache.delete("key template")` | [`@cache.invalidates(tags=[...])`][pashe.Cache.invalidates]: it drops tags, not keys | [invalidates](../cache/invalidation/invalidates.md) |
| `@cache.rate_limit(limit, period, ttl)` | [`RateLimiter`][pashe.RateLimiter] with a [`FixedWindow`][pashe.ratelimit.FixedWindow]; cashews' `ttl` ban is `ban_for` | [`FixedWindow`](../ratelimit/fixed-window.md) |
| `@cache.slice_rate_limit(limit, period)` | [`SlidingWindow`][pashe.ratelimit.SlidingWindow] | [`SlidingWindow`](../ratelimit/sliding-window.md) |
| `condition=` | [`when`][pashe.options.Store(when)] | [Storing only some results](../options/store/index.md) |
| `time_condition=` | [`slower_than`][pashe.options.Store(slower_than)] | [`slower_than`](../options/store/slower-than.md) |
| `pickle_type=` | a [`codec`][pashe.Cache(codec)], such as [`PickleCodec`][pashe.codecs.PickleCodec] | [Codecs](../cache/codecs/index.md) |
| `"redis://...?client_side=true"` | [`NearCacheBackend`][pashe.backends.NearCacheBackend] with a [`RedisPubSubBus`][pashe.contrib.redis.RedisPubSubBus] | [NearCacheBackend](../backends/near-cache/index.md) |
| `cache.get(key)`, `cache.set(key, ...)`, `cache.delete(key)` | `get`, `set` and `delete` of the cached function, with its arguments; or [`cache.values`][pashe.Cache.values] for keys of yours | [get, set, refresh, delete](../cache/methods/index.md) |
| `cache.clear()`, `cache.delete_match("report:*")` | [`cache.invalidate_all()`][pashe.Cache.invalidate_all], with no scan; or [`cache.delete_all(starting_with="report:")`][pashe.Cache.delete_all], to free the space | [invalidate_all and delete_all](../cache/invalidation/invalidate-all.md) |

Two cashews decorators have no counterpart. `@cache.hit` refreshes after a number of hits, and
pashe only counts time. `@cache.circuit_breaker` wraps your function, while pashe's
[`CircuitBreaker`][pashe.backends.CircuitBreaker] guards the backend. For your function, put a
breaker from another library under the cache, as [`if_error`](../options/stale/if-error.md)
shows.

## Move from aiocache

| In aiocache | In pashe | Guide |
| --- | --- | --- |
| `SimpleMemoryCache`, `RedisCache`, `MemcachedCache` | [`MemoryBackend`][pashe.backends.MemoryBackend], [`RedisBackend`][pashe.contrib.redis.RedisBackend], [`MemcachedBackend`][pashe.backends.MemcachedBackend] | [Backends](../backends/index.md) |
| `@cached(ttl=...)` | [`@cache(ttl=...)`][pashe.Cache.__call__] | [Cached function](../cache/function.md) |
| `key=` or `key_builder=` | [`key`][pashe.Cache.__call__(key)], a template over the arguments | [key](../cache/key/index.md) |
| `namespace=` | [`prefix`][pashe.Cache(prefix)] | [key](../cache/key/index.md) |
| `noself=True` | nothing to do: `self` and `cls` stay out of the default key | [Cached function](../cache/function.md) |
| `@cached_stampede(lease=...)` | [`lock_for`][pashe.options.Stampede(lock_for)] | [`lock_for`](../options/stampede/lock-for.md) |
| `@multi_cached(keys_from_attr=...)` | [`@cache.batch(...)`][pashe.Cache.batch] | [batch](../cache/batch.md) |
| `skip_cache_func=` | [`when`][pashe.options.Store(when)], with the meaning flipped: it says what to store | [Storing only some results](../options/store/index.md) |
| `serializer=` | a [`codec`][pashe.Cache(codec)] | [Codecs](../cache/codecs/index.md) |
| `cache.get`, `cache.set`, `cache.delete` | `get`, `set` and `delete` of the cached function; or [`cache.values`][pashe.Cache.values] for keys of yours | [get, set, refresh, delete](../cache/methods/index.md) |
| `cache.clear(namespace=...)` | [`cache.invalidate_all()`][pashe.Cache.invalidate_all], or [`cache.delete_all()`][pashe.Cache.delete_all] to free the space | [invalidate_all and delete_all](../cache/invalidation/invalidate-all.md) |

aiocache has no tags, stale results, near cache or rate limits. pashe adds them when you need
them: [tags](../cache/invalidation/tags.md), [Stale results](../options/stale/index.md),
[NearCacheBackend](../backends/near-cache/index.md),
[RateLimiter](../ratelimit/index.md).

## What works differently

### Your cache starts empty

Your cache starts empty. pashe builds its own keys and stores its own entry format, so it
can't read what cashews or aiocache wrote. Deploy it with an empty cache, or with a new
`prefix`, and expect a burst of misses at first.

### TTL is required

`ttl` is required. aiocache keeps a result forever when you leave `ttl` out. pashe makes you
choose one on every decorator: [ttl](../cache/ttl.md).

### Annotations decide types

The return annotation decides the type. cashews pickles values in Redis by default, and
aiocache's `RedisCache` uses JSON. pashe's default [`JsonCodec`][pashe.codecs.JsonCodec] stores
what JSON holds, such as dicts and `TypedDict`s, and refuses a type it can't give back when you
decorate the function; the msgspec and pydantic codecs rebuild dataclasses and models. Pick a
codec that fits your types: [Codecs](../cache/codecs/index.md).

### None is a hit

A `None` result is a hit. aiocache reads a stored `None` as a miss, so a function that
returns `None` reaches its source on every call. pashe stores it like any other result. For
"there's no such thing", raise an error and keep it with [Negative caching](../options/negative.md).

### Sync code works too

Sync code works too. cashews and aiocache are async only. pashe has a [`Cache`][pashe.Cache]
for `def` functions and an [`AsyncCache`][pashe.AsyncCache] for `async def` ones, with the same
options.

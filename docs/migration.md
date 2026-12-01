# Migration

Coming from cashews or aiocache? This page maps what you use there to what pashe calls it, and
lists the differences that bite during a move. The tables follow cashews 7.6.0 and aiocache
0.12.3, the versions [the comparison](deep-dive/comparison.md) covers.

## Move from cashews

| In cashews | In pashe | Guide |
| --- | --- | --- |
| `cache.setup("mem://")`, `"redis://..."` | [`Cache`][pashe.Cache] over a [`MemoryBackend`][pashe.backends.MemoryBackend] or a [`RedisBackend`][pashe.contrib.redis.RedisBackend] | [Backends](concepts/backends.md) |
| `cache.setup("disk://")` | [`SQLiteBackend`][pashe.backends.SQLiteBackend], the closest: it's on disk too, but it isn't diskcache | [SQLiteBackend](concepts/sqlite.md) |
| `@cache(ttl=...)` | [`@cache(ttl=...)`][pashe.Cache.__call__] | [Cached function](concepts/functions.md) |
| `key="user:{user_id}"` | [`key`][pashe.Cache.__call__(key)], the same braces | [key](concepts/keys.md) |
| `prefix=` on each decorator | [`prefix`][pashe.Cache(prefix)], once for the whole cache | [key](concepts/keys.md) |
| `@cache.early(early_ttl=...)` | [`refresh_early`][pashe.options.Stampede(refresh_early)] | [`refresh_early`](concepts/stampede.md#before-the-end) |
| `@cache.soft(soft_ttl=...)`, `@cache.failover(exceptions=...)` | [`if_error`][pashe.options.Stale(if_error)] with an [`IfError`][pashe.options.IfError] | [`if_error`](concepts/stale.md#when-the-source-fails) |
| `@cache(lock=True)` | [`lock_for`][pashe.options.Stampede(lock_for)] | [`lock_for`](concepts/stampede.md#between-processes) |
| concurrent calls of one key share a task | [`share_loads`][pashe.options.Stampede(share_loads)], on by default | [`share_loads`](concepts/stampede.md#in-one-process) |
| `@cache.locked(...)` | [`Locks.lock`][pashe.Locks.lock] | [Locks](concepts/locks.md) |
| `tags=[...]` and `cache.delete_tags(...)` | [`tags`][pashe.Cache.__call__(tags)] and [`invalidate_tags`][pashe.Cache.invalidate_tags] | [tags](concepts/invalidation.md#tags) |
| `@cache.delete("key template")` | [`@cache.invalidates(tags=[...])`][pashe.Cache.invalidates]: it drops tags, not keys | [invalidates](concepts/invalidation.md#after-a-write) |
| `@cache.rate_limit(limit, period, ttl)` | [`RateLimiter`][pashe.RateLimiter] with a [`FixedWindow`][pashe.ratelimit.FixedWindow]; cashews' `ttl` ban is `ban_for` | [`FixedWindow`](concepts/rate-limits.md#fixed-window) |
| `@cache.slice_rate_limit(limit, period)` | [`SlidingWindow`][pashe.ratelimit.SlidingWindow] | [`SlidingWindow`](concepts/rate-limits.md#sliding-window) |
| `condition=` | [`when`][pashe.options.Store(when)] | [Storing only some results](concepts/store.md) |
| `time_condition=` | [`slower_than`][pashe.options.Store(slower_than)] | [`slower_than`](concepts/store.md#fast-results) |
| `pickle_type=` | a [`codec`][pashe.Cache(codec)], such as [`PickleCodec`][pashe.codecs.PickleCodec] | [Codecs](concepts/codecs.md) |
| `"redis://...?client_side=true"` | [`NearCacheBackend`][pashe.backends.NearCacheBackend] with a [`RedisPubSubBus`][pashe.contrib.redis.RedisPubSubBus] | [NearCacheBackend](concepts/near-cache.md) |
| `cache.get(key)`, `cache.set(key, ...)`, `cache.delete(key)` | `get`, `set` and `delete` of the cached function, with its arguments; or [`cache.values`][pashe.Cache.values] for keys of yours | [get, set, refresh, delete](concepts/reading-and-writing.md) |
| `cache.clear()`, `cache.delete_match("report:*")` | [`cache.invalidate_all()`][pashe.Cache.invalidate_all], with no scan; or [`cache.delete_all(starting_with="report:")`][pashe.Cache.delete_all], to free the space | [invalidate_all and delete_all](concepts/invalidation.md#everything) |

Two cashews decorators have no counterpart. `@cache.hit` refreshes after a number of hits, and
pashe only counts time. `@cache.circuit_breaker` wraps your function, while pashe's
[`CircuitBreaker`][pashe.breakers.CircuitBreaker] guards the backend. For your function, put a
breaker from another library under the cache, as [`if_error`](concepts/stale.md#when-the-source-fails)
shows.

## Move from aiocache

| In aiocache | In pashe | Guide |
| --- | --- | --- |
| `SimpleMemoryCache`, `RedisCache`, `MemcachedCache` | [`MemoryBackend`][pashe.backends.MemoryBackend], [`RedisBackend`][pashe.contrib.redis.RedisBackend], [`MemcachedBackend`][pashe.backends.MemcachedBackend] | [Backends](concepts/backends.md) |
| `@cached(ttl=...)` | [`@cache(ttl=...)`][pashe.Cache.__call__] | [Cached function](concepts/functions.md) |
| `key=` or `key_builder=` | [`key`][pashe.Cache.__call__(key)], a template over the arguments | [key](concepts/keys.md) |
| `namespace=` | [`prefix`][pashe.Cache(prefix)] | [key](concepts/keys.md) |
| `noself=True` | nothing to do: `self` and `cls` stay out of the default key | [Cached function](concepts/functions.md) |
| `@cached_stampede(lease=...)` | [`lock_for`][pashe.options.Stampede(lock_for)] | [`lock_for`](concepts/stampede.md#between-processes) |
| `@multi_cached(keys_from_attr=...)` | [`@cache.batch(...)`][pashe.Cache.batch] | [batch](concepts/batches.md) |
| `skip_cache_func=` | [`when`][pashe.options.Store(when)], with the meaning flipped: it says what to store | [Storing only some results](concepts/store.md) |
| `serializer=` | a [`codec`][pashe.Cache(codec)] | [Codecs](concepts/codecs.md) |
| `cache.get`, `cache.set`, `cache.delete` | `get`, `set` and `delete` of the cached function; or [`cache.values`][pashe.Cache.values] for keys of yours | [get, set, refresh, delete](concepts/reading-and-writing.md) |
| `cache.clear(namespace=...)` | [`cache.invalidate_all()`][pashe.Cache.invalidate_all], or [`cache.delete_all()`][pashe.Cache.delete_all] to free the space | [invalidate_all and delete_all](concepts/invalidation.md#everything) |

aiocache has no tags, stale results, near cache or rate limits. pashe adds them when you need
them: [tags](concepts/invalidation.md#tags), [Stale results](concepts/stale.md),
[NearCacheBackend](concepts/near-cache.md),
[RateLimiter](concepts/rate-limits.md).

## What works differently

### Your cache starts empty

Your cache starts empty. pashe builds its own keys and stores its own entry format, so it
can't read what cashews or aiocache wrote. Deploy it with an empty cache, or with a new
`prefix`, and expect a burst of misses at first.

### TTL is required

`ttl` is required. aiocache keeps a result forever when you leave `ttl` out. pashe makes you
choose one on every decorator: [ttl](concepts/freshness.md).

### Annotations decide types

The return annotation decides the type. cashews pickles values in Redis by default, and
aiocache's `RedisCache` uses JSON. pashe's default [`JsonCodec`][pashe.codecs.JsonCodec] stores
what JSON holds, such as dicts and `TypedDict`s, and refuses a type it can't give back when you
decorate the function; the msgspec and pydantic codecs rebuild dataclasses and models. Pick a
codec that fits your types: [Codecs](concepts/codecs.md).

### None is a hit

A `None` result is a hit. aiocache reads a stored `None` as a miss, so a function that
returns `None` reaches its source on every call. pashe stores it like any other result. For
"there's no such thing", raise an error and keep it with [Negative caching](concepts/negative.md).

### Sync code works too

Sync code works too. cashews and aiocache are async only. pashe has a [`Cache`][pashe.Cache]
for `def` functions and an [`AsyncCache`][pashe.AsyncCache] for `async def` ones, with the same
options.

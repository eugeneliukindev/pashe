# Caches

`pashe` exports the caches and the types of what they decorate, the locks and the rate limiter.
The async classes have the same methods as the sync ones, awaited.

## What each object offers

Each object has the operations of its model: a cached function loads and keeps its results by its
policy, and values are a store by keys of yours. The examples call `get_user(user_id: int)` and
`get_users(user_ids: list[int])`. On the async side every method of the tables is awaited, and the
objects are `AsyncCache`, `AsyncCachedFunction`, `AsyncCachedBatchFunction`, `AsyncValues`,
`AsyncLocks` and `AsyncRateLimiter`.

### [`Cache`][pashe.Cache]

`cache = Cache(backend, prefix=..., codec=..., hooks=..., fallback=..., compressor=..., key_secret=..., clock=...)`

| Method | Call | Returns | Raises |
| --- | --- | --- | --- |
| [`__call__`][pashe.Cache.__call__] | `@cache(ttl, key=..., tags=..., stale=..., stampede=..., load=..., store=..., negative=...)` | a decorator that makes a `CachedFunction` | `InvalidOptionsError` |
| [`batch`][pashe.Cache.batch] | `@cache.batch(ttl, key=..., tags=..., stale=..., stampede=..., load=..., store=...)` | a decorator that makes a `CachedBatchFunction` | `TypeError`, `InvalidOptionsError` |
| [`values`][pashe.Cache.values] | `cache.values(name, value_type, ttl=..., tags=..., stale=..., stampede=..., load=..., store=..., negative=...)` | `Values` | `InvalidOptionsError` |
| [`invalidates`][pashe.Cache.invalidates] | `@cache.invalidates(tags=[...], invalidation=...)` | a decorator of a function that writes | `TypeError` |
| [`invalidate_tags`][pashe.Cache.invalidate_tags] | `cache.invalidate_tags(*tags, invalidation=...)` | `None` | `TypeError`, `BackendError` |
| [`invalidate_all`][pashe.Cache.invalidate_all] | `cache.invalidate_all(invalidation=...)` | `None` | `TypeError`, `BackendError` |
| [`delete_all`][pashe.Cache.delete_all] | `cache.delete_all(starting_with=...)` | how many keys went | `TypeError`, `InvalidOptionsError`, `BackendError` |
| [`fill`][pashe.Cache.fill] | `cache.fill(template, *args, **kwargs)` | the filled template | `InvalidOptionsError`, `TypeError` |
| [`ping`][pashe.Cache.ping] | `cache.ping()` | `None` | `BackendError` |
| [`close`][pashe.Cache.close] | `cache.close()`, or `with cache:` | `None` | |

### [`CachedFunction`][pashe.CachedFunction]

Made by `@cache(...)`. Its methods take the arguments of the function, and a load raises what the
function raises.

| Method | Call | Returns | Raises |
| --- | --- | --- | --- |
| [`__call__`][pashe.CachedFunction.__call__] | `get_user(1)` | the cached result, or the loaded one | `NotFoundError`, `TypeError`, `LoadTimeoutError` |
| [`get`][pashe.CachedFunction.get] | `get_user.get(1)` | the fresh result, or `None`; loads nothing | `BackendError`, `NotFoundError` |
| [`set`][pashe.CachedFunction.set] | `get_user.set(user, 1)` | `None` | `BackendError` |
| [`delete`][pashe.CachedFunction.delete] | `get_user.delete(1)` | whether there was a result | `BackendError` |
| [`refresh`][pashe.CachedFunction.refresh] | `get_user.refresh(1)` | the result, loaded now | `LoadTimeoutError` |
| [`invalidate_all`][pashe.CachedFunction.invalidate_all] | `get_user.invalidate_all(invalidation=...)` | `None` | `TypeError`, `BackendError` |

### [`CachedBatchFunction`][pashe.CachedBatchFunction]

Made by `@cache.batch(...)`. A load raises what the function raises.

| Method | Call | Returns | Raises |
| --- | --- | --- | --- |
| [`__call__`][pashe.CachedBatchFunction.__call__] | `get_users([1, 2])` | `{item: result}` of the items found | `TypeError`, `LoadTimeoutError` |
| [`get`][pashe.CachedBatchFunction.get] | `get_users.get([1, 2])` | `{item: result}` of the items with a fresh one; loads nothing | `BackendError` |
| [`set`][pashe.CachedBatchFunction.set] | `get_users.set({1: user})` | `None` | `BackendError` |
| [`delete`][pashe.CachedBatchFunction.delete] | `get_users.delete([1, 2])` | how many results there were | `BackendError` |
| [`refresh`][pashe.CachedBatchFunction.refresh] | `get_users.refresh([1, 2])` | `{item: result}` of the items found, loaded now | `BackendError`, `LoadTimeoutError` |
| [`invalidate_all`][pashe.CachedBatchFunction.invalidate_all] | `get_users.invalidate_all(invalidation=...)` | `None` | `TypeError`, `BackendError` |

### [`Values`][pashe.Values]

Made by `users = cache.values("users", User, ttl=60)`. Its methods take keys of yours, and refuse
one that starts with `__` with `InvalidOptionsError`.

| Method | Call | Returns | Raises |
| --- | --- | --- | --- |
| [`get_or_load`][pashe.Values.get_or_load] | `users.get_or_load(key, load)` | the cached value, or the loaded one | `NotFoundError`, `LoadTimeoutError` |
| [`get`][pashe.Values.get] | `users.get(key)` | the fresh value, or `None` | `BackendError` |
| [`get_many`][pashe.Values.get_many] | `users.get_many(keys)` | `{key: value}` of the keys found | `BackendError` |
| [`set`][pashe.Values.set] | `users.set(key, value, ttl=...)` | `None` | `InvalidOptionsError`, `BackendError` |
| [`set_many`][pashe.Values.set_many] | `users.set_many({key: value}, ttl=...)` | `None` | `InvalidOptionsError`, `BackendError` |
| [`add`][pashe.Values.add] | `users.add(key, value, ttl=...)` | whether it stored | `InvalidOptionsError`, `BackendError` |
| [`touch`][pashe.Values.touch] | `users.touch(key, ttl=...)` | whether there was a value | `InvalidOptionsError`, `BackendError` |
| [`delete`][pashe.Values.delete] | `users.delete(key)` | whether there was a value | `BackendError` |
| [`delete_many`][pashe.Values.delete_many] | `users.delete_many(keys)` | how many values there were | `BackendError` |
| [`invalidate_all`][pashe.Values.invalidate_all] | `users.invalidate_all(invalidation=...)` | `None` | `TypeError`, `BackendError` |

`BackendError` of `get`, `set` and their `_many` comes only from a cache with no fallback; with one,
the fallback answers and keeps them. `add` raises it either way.

### [`Locks`][pashe.Locks] and [`RateLimiter`][pashe.RateLimiter]

`locks = Locks(backend, ...)` and `limiter = RateLimiter(backend, ...)`.

| Method | Call | Returns | Raises |
| --- | --- | --- | --- |
| [`Locks.lock`][pashe.Locks.lock] | `with locks.lock(key, ttl=..., timeout=..., max_holders=...):` | a `Lock` | `LockTimeoutError`, `TypeError`, `InvalidOptionsError` |
| [`Locks.try_lock`][pashe.Locks.try_lock] | `locks.try_lock(key, ttl=..., max_holders=...)` | a `Lock`, or `None` if it's taken | `TypeError`, `InvalidOptionsError` |
| [`Locks.locked`][pashe.Locks.locked] | `@locks.locked(ttl=..., key=..., timeout=..., max_holders=...)` | a decorator | `TypeError`, `InvalidOptionsError` |
| [`RateLimiter.count`][pashe.RateLimiter.count] | `limiter.count(limit, key, cost=..., fail_open=...)` | a `RateLimitState`, or `None` if the backend failed | `RateLimitedError`, `BackendError`, `WrongTypeError`, `InvalidOptionsError` |
| [`RateLimiter.limited`][pashe.RateLimiter.limited] | `@limiter.limited(limit, key=..., cost=..., fail_open=...)` | a decorator | `TypeError`, `InvalidOptionsError` |

### Context managers

| Function | Call | What it does |
| --- | --- | --- |
| [`no_cache`][pashe.no_cache] | `with pashe.no_cache():` | every cached call in the block loads, and stores what it loaded |
| [`memo`][pashe.memo] | `with pashe.memo():` | the calls of one key in the block read the backend once |

::: pashe.Cache

::: pashe.AsyncCache

::: pashe.CachedFunction
    options:
      merge_init_into_class: false  # made by the cache, not by hand

::: pashe.AsyncCachedFunction
    options:
      merge_init_into_class: false  # made by the cache, not by hand

::: pashe.CachedBatchFunction
    options:
      merge_init_into_class: false  # made by the cache, not by hand

::: pashe.AsyncCachedBatchFunction
    options:
      merge_init_into_class: false  # made by the cache, not by hand

::: pashe.Values
    options:
      merge_init_into_class: false  # made by the cache, not by hand

::: pashe.AsyncValues
    options:
      merge_init_into_class: false  # made by the cache, not by hand

::: pashe.no_cache

::: pashe.memo

::: pashe.Locks

::: pashe.AsyncLocks

::: pashe.RateLimiter

::: pashe.AsyncRateLimiter

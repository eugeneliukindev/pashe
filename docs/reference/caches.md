# Caches

`pashe` exports the caches and the types of what they decorate, the locks and the rate limiter.
The async classes have the same methods as the sync ones, awaited.

## What each object offers

Each object has the operations of its model: a cached function loads and keeps its results by its
policy, a slot keeps what you set by the arguments of a function, and entries are a store of values
by keys of yours. The examples call `get_user(user_id: int)`, `session(sid: str)` and
`get_users(user_ids: list[int])`. On the async side every method of the tables is awaited, and the
objects are `AsyncCache`, `AsyncCachedFunction`, `AsyncCachedSlot`, `AsyncCachedBatchFunction`,
`AsyncEntries`, `AsyncLocks` and `AsyncRateLimiter`.

### [`Cache`][pashe.Cache]

`cache = Cache(backend, prefix=..., codec=..., hooks=..., fallback=..., compressor=..., key_secret=..., clock=...)`

| Method | Call | Returns | Raises |
| --- | --- | --- | --- |
| [`__call__`][pashe.Cache.__call__] | `@cache(ttl, key=..., tags=..., stale=..., stampede=..., load=..., store=..., negative=...)` | a decorator that makes a `CachedFunction` | `InvalidOptionsError` |
| [`slot`][pashe.Cache.slot] | `@cache.slot(ttl, key=..., tags=...)` | a decorator that makes a `CachedSlot` | `InvalidOptionsError` |
| [`batch`][pashe.Cache.batch] | `@cache.batch(ttl, key=..., tags=..., stale=..., stampede=..., load=..., store=...)` | a decorator that makes a `CachedBatchFunction` | `TypeError`, `InvalidOptionsError` |
| [`entries`][pashe.Cache.entries] | `cache.entries(name, value_type, ttl=..., stale=..., stampede=..., load=..., store=..., negative=...)` | `Entries` | `InvalidOptionsError` |
| [`invalidates`][pashe.Cache.invalidates] | `@cache.invalidates(tags=[...])` | a decorator of a function that writes | `TypeError` |
| [`invalidate_tags`][pashe.Cache.invalidate_tags] | `cache.invalidate_tags(*tags, invalidation=...)` | `None` | `TypeError`, `BackendError` |
| [`invalidate_all`][pashe.Cache.invalidate_all] | `cache.invalidate_all()` | `None` | `BackendError` |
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
| [`get`][pashe.CachedSlot.get] | `get_user.get(1)` | the fresh result, or `None`; loads nothing | `BackendError`, `NotFoundError` |
| [`set`][pashe.CachedSlot.set] | `get_user.set(user, 1)` | `None` | `BackendError` |
| [`delete`][pashe.CachedSlot.delete] | `get_user.delete(1)` | whether there was a result | `BackendError` |
| [`refresh`][pashe.CachedFunction.refresh] | `get_user.refresh(1)` | the result, loaded now | `LoadTimeoutError` |
| [`invalidate_all`][pashe.CachedSlot.invalidate_all] | `get_user.invalidate_all()` | `None` | `BackendError` |

### [`CachedSlot`][pashe.CachedSlot]

Made by `@cache.slot(...)`. Its methods take the arguments of the function, which never runs.

| Method | Call | Returns | Raises |
| --- | --- | --- | --- |
| [`get`][pashe.CachedSlot.get] | `session.get("abc")` | the fresh value, or `None` | `BackendError` |
| [`set`][pashe.CachedSlot.set] | `session.set(value, "abc")` | `None` | `BackendError` |
| [`delete`][pashe.CachedSlot.delete] | `session.delete("abc")` | whether there was a value | `BackendError` |
| [`invalidate_all`][pashe.CachedSlot.invalidate_all] | `session.invalidate_all()` | `None` | `BackendError` |

### [`CachedBatchFunction`][pashe.CachedBatchFunction]

Made by `@cache.batch(...)`. A load raises what the function raises.

| Method | Call | Returns | Raises |
| --- | --- | --- | --- |
| [`__call__`][pashe.CachedBatchFunction.__call__] | `get_users([1, 2])` | `{item: result}` of the items found | `TypeError`, `LoadTimeoutError` |
| [`delete`][pashe.CachedBatchFunction.delete] | `get_users.delete(1)` | whether there was a result | `BackendError` |
| [`invalidate_all`][pashe.CachedBatchFunction.invalidate_all] | `get_users.invalidate_all()` | `None` | `BackendError` |

### [`Entries`][pashe.Entries]

Made by `users = cache.entries("users", User, ttl=60)`. Its methods take keys of yours, and refuse
one that starts with `__` with `InvalidOptionsError`.

| Method | Call | Returns | Raises |
| --- | --- | --- | --- |
| [`get_or_load`][pashe.Entries.get_or_load] | `users.get_or_load(key, load, tags=...)` | the cached value, or the loaded one | `NotFoundError`, `LoadTimeoutError` |
| [`get`][pashe.Entries.get] | `users.get(key, tags=...)` | the fresh value, or `None` | `BackendError` |
| [`get_many`][pashe.Entries.get_many] | `users.get_many(keys, tags=...)` | `{key: value}` of the keys found | `BackendError` |
| [`set`][pashe.Entries.set] | `users.set(key, value, ttl=..., tags=...)` | `None` | `BackendError` |
| [`set_many`][pashe.Entries.set_many] | `users.set_many({key: value}, ttl=..., tags=...)` | `None` | `BackendError` |
| [`add`][pashe.Entries.add] | `users.add(key, value, ttl=..., tags=...)` | whether it stored | `BackendError` |
| [`touch`][pashe.Entries.touch] | `users.touch(key, ttl=..., tags=...)` | whether there was a value | `BackendError` |
| [`delete`][pashe.Entries.delete] | `users.delete(key)` | whether there was a value | `BackendError` |
| [`invalidate_all`][pashe.Entries.invalidate_all] | `users.invalidate_all()` | `None` | `BackendError` |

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
| [`RateLimiter.limited`][pashe.RateLimiter.limited] | `@limiter.limited(limit, key=...)` | a decorator | `TypeError` |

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

::: pashe.CachedSlot
    options:
      merge_init_into_class: false  # made by the cache, not by hand

::: pashe.AsyncCachedSlot
    options:
      merge_init_into_class: false  # made by the cache, not by hand

::: pashe.Entries
    options:
      merge_init_into_class: false  # made by the cache, not by hand

::: pashe.AsyncEntries
    options:
      merge_init_into_class: false  # made by the cache, not by hand

::: pashe.no_cache

::: pashe.memo

::: pashe.Locks

::: pashe.AsyncLocks

::: pashe.RateLimiter

::: pashe.AsyncRateLimiter

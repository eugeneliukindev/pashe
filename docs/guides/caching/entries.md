# Entries by keys of yours

Is there no function to decorate? Say, the key comes from a request, or the load is a few lines
inside a handler. Then make [`cache.entries(...)`][pashe.Cache.entries] once and call it with keys
of your own:

=== "Sync"

    ```python hl_lines="15 24"
    --8<-- "caching_functions/entries_sync.py:show"
    ```

=== "Async"

    ```python hl_lines="15 24"
    --8<-- "caching_functions/entries_async.py:show"
    ```

[`get_or_load`][pashe.Entries.get_or_load] does what a call of a cached function does: it answers
from the cache, or calls the load and stores what it returns. It takes the same
[`ttl`][pashe.Cache.entries(ttl)], `stale`, `stampede`, `load`, `store` and `negative` as
`@cache(...)`.
The value decodes as the type you give, since a load of no arguments says nothing about it.

Why make it once, and not per call? The calls of one `Entries` share their loads, as the calls of
one cached function do. Two `Entries` share nothing.

The methods of `Entries` are listed in the [API reference](../../reference/caches.md#entries): `get_or_load`,
`get`, `get_many`, `set`, `set_many`, `add`, `touch`, `delete` and `invalidate_all`. What each
costs over Redis is in [What a call costs](../../deep-dive/cost.md#entries).

!!! tip "`add` or a lock?"

    `add` stores a value that calls read later, such as the first of several results: of two
    processes that add one key, one stores. To run a job in one process at a time, take a
    [lock](../locks.md): it's extended while the job runs and freed when it ends.

While the backend fails, a cache with a [fallback](../setup/fallback.md) answers `get` and keeps
`set` there; without one, they raise `BackendError`. `add` raises either way.

A key is the text you give, under the cache's `prefix`. [`cache.fill`][pashe.Cache.fill] makes one
with a digest, such as `cache.fill("user:{email:hmac}", email=email)`. Pass `get` and `set` the
tags the value was stored with: a value stored with other tags is a miss. A key or a tag can't
start with `__`, since the cache's own keys do.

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

| Method | What it does |
| --- | --- |
| [`get_or_load(key, load, tags=...)`][pashe.Entries.get_or_load] | the cached value, or the load's result, stored |
| [`get(key, tags=...)`][pashe.Entries.get] | the fresh value, or `None`; it loads nothing |
| [`set(key, value, tags=...)`][pashe.Entries.set] | store a value |
| [`delete(key)`][pashe.Entries.delete] | delete the value from the backend |
| [`invalidate_all()`][pashe.Entries.invalidate_all] | make every value of these entries a miss |

A key is the text you give, under the cache's `prefix`. [`cache.fill`][pashe.Cache.fill] makes one
with a digest, such as `cache.fill("user:{email:hmac}", email=email)`. Pass `get` and `set` the
tags the value was stored with: a value stored with other tags is a miss. A key or a tag can't
start with `__`, since the cache's own keys do.

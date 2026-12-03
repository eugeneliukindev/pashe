# What is in Redis

This page shows what a cache stores in its backend, for when you look at Redis with `redis-cli`.
Every key starts with the cache's `prefix`; the examples use `prefix="shop:"`.

## Cached result

=== "Sync"

    ```python hl_lines="30 33"
    --8<-- "storage/cached_result_sync.py"

    --8<-- "storage/cached_result_sync.use"
    ```

=== "Async"

    ```python hl_lines="37"
    --8<-- "storage/cached_result_async.py"

    --8<-- "storage/cached_result_async.use"
    ```

Called at the moment `1764000000`, `get_user(1)` stores a line of text, then the value:

```console
$ redis-cli --raw GET shop:user:1
1 1764000300.0 0.25 result plain 9687dfb8c0ce3423 0be3ab06f1d5cb80.2a52433990c0d300.1d946d7d1a335ac0
{"id":1,"name":"Ada"}
```

### Header

The words of the first line, in their order:

| Field | Here | What it is |
| --- | --- | --- |
| format | `1` | an entry of another format is a miss |
| `stale_at` | `1764000300.0` | when the result stops being fresh: the moment of the call plus `ttl` |
| `load_seconds` | `0.25` | how long the load took; `Stampede(refresh_early=XFetch())` refreshes that much earlier |
| kind | `result` | or `not_found`: it's a "not found" stored by `NotFound` |
| packing | `plain` | or `compressed`: the payload went through the compressor, before the cipher |
| `type_fingerprint` | `9687dfb8c0ce3423` | a hash of the return type and its fields; when a deploy changes it, the entry is a miss |
| `tag_versions` | `0be3ab06f1d5cb80...` | each tag's version when the result was stored, between dots: of `users`, then of the function and of the cache |

### Payload

Everything after the first line is the payload: the value, as the codec wrote it, the compressor
shrank it and the [cipher](../concepts/cache/ciphers/index.md) encrypted it. It may hold line breaks of its own.

### TTL

The key lives 360 seconds in Redis: 300 for `ttl` plus 60 for the longest stale window. During
the last 60 seconds the key is still there, but `stale_at` has passed. The cache returns the
stale result at once and refreshes it in the background.

## Keys

The cache stores keys of its own under `prefix + "__"`, so your keys must not start with `"__"`:

| Key | Value | What it's for |
| --- | --- | --- |
| `shop:__tag:users` | 16 random hex digits | the version of the tag `users`; `invalidate_tags("users")` sets another one, and every entry stored with the old one turns into a miss, without scanning keys |
| `shop:__tag:__function:user:{user_id}` | 16 random hex digits | the version every entry of `get_user` carries, named by its `key` template, or by `shop.get_user` when it has none; `get_user.invalidate_all()` changes it |
| `shop:__tag:__all` | 16 random hex digits | the version every entry of the cache carries; `cache.invalidate_all()` changes it |
| `shop:__load_lock:user:1` | its owner's token | the `Stampede.lock_ttl` lock while one caller loads `user:1` |
| `shop:__refresh_lock:user:1` | its owner's token | the lock for the single background refresh of `user:1` |
| `shop:__lock:report` | its owner's token | a lock taken by `locks.lock("report", ...)`, `try_lock` or `locked`, under the prefix `shop:` |
| `shop:__lock_slot:1:report` | its owner's token | the second holder of a lock of `max_holders`, then `__lock_slot:2:report` and so on; the first takes `__lock:report` |
| `shop:__rate_limit:sliding:100/60s:ip:1.2.3.4:w29400000` | a count, as text | a counter of a `SlidingWindow` of 100 calls per 60 seconds, one per fixed window: `w` and the number of the window, the Unix time divided by `per` |
| `shop:__rate_limit:fixed:5/60s/300s:login:ada` | a count, as text | the counter of a `FixedWindow` of 5 calls per 60 seconds, with a 300-second ban |

### Lifetimes

A lock lives for its `ttl` unless it's extended, and a counter of a limit lives for its window. The
version of a tag of yours lives for 30 days, and one read in a thousand gives one of its tags 30 days
more, so a tag you use stays and one you forgot goes. When a version is gone, the entries of its tag
are misses. The versions of `__all` and of a function have no TTL.

## Near cache

By default, `RedisPubSubBus` publishes on the channel `pashe:invalidation`, `PsycopgBus` on `pashe_invalidation`
and `AsyncNATSBus` on the subject `pashe.invalidation`. A message is JSON:

```json
{"keys": ["shop:user:1"]}
```

`{"keys": null}` drops every copy, as after a reconnect.

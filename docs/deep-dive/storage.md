# What is in Redis

This page shows what a cache keeps in its backend, for when you look at Redis with `redis-cli`.
Every key starts with the cache's `prefix`; the examples use `prefix="shop:"`.

## A cached result

=== "Sync"

    ```python hl_lines="16"
    --8<-- "storage/cached_result_sync.py"
    ```

=== "Async"

    ```python hl_lines="16"
    --8<-- "storage/cached_result_async.py"
    ```

Called at the moment `1764000000`, `get_user(1)` stores 69 bytes under `shop:user:1`:

```text
01 | 41 da 49 20 8b 00 00 00 | 00 00 00 00 | 00 | 96 87 df b8 c0 ce 34 23 | 00 03 | 0b e3 ab 06 f1 d5 cb 80 | 2a 52 43 39 90 c0 d3 00 | 1d 94 6d 7d 1a 33 5a c0 | {"id":1,"name":"Ada"}
```

| Bytes | Field | Here | What it is |
| ---: | --- | --- | --- |
| 1 | format | `1` | an entry of another format is a miss |
| 8 | `stale_at` | `1764000300.0` | when the result stops being fresh: the moment of the call plus `ttl` |
| 4 | `load_seconds` | `0.0` | how long the load took, a 32-bit float; `Stampede(refresh_early=XFetch())` refreshes that much earlier |
| 1 | flags | `0` | bit 1, `not_found`: it's a "not found" kept by `Negative`; bit 2, `compressed`: the payload went through the compressor |
| 8 | `type_fingerprint` | `0x9687dfb8c0ce3423` | a hash of the return type and its fields; when a deploy changes it, the entry is a miss |
| 2 | tags | `3` | how many tag versions follow: of `users`, then of the function and of the cache |
| 8 each | `tag_versions` | `856716400446000000` | each tag's version when the result was stored |
| the rest | payload | `{"id":1,"name":"Ada"}` | the value, as the codec wrote it and the compressor shrank it |

The numbers are big-endian. The header is 48 bytes here, and the payload follows it unchanged. So
`redis-cli GET` shows a few unreadable bytes, then the value.

The key lives 360 seconds in Redis: 300 for `ttl` plus 60 for the longest `Stale` window. During
the last 60 seconds the key is still there, but `stale_at` has passed. The cache returns the
stale result at once and refreshes it in the background.

## The keys of the cache

The cache keeps keys of its own under `prefix + "__"`, so your keys must not start with `"__"`:

| Key | Value | What it's for |
| --- | --- | --- |
| `shop:__tag:users` | `856716400446000000`, as text | the version of the tag `users`; `invalidate_tags("users")` adds a million to it, and every entry stored with the old one turns into a miss, without scanning keys; a soft invalidation adds 1, and such an entry turns stale |
| `shop:__tag:__function:shop.get_user` | a version, as text | the version every entry of `get_user` carries; `get_user.invalidate_all()` changes it |
| `shop:__tag:__all` | a version, as text | the version every entry of the cache carries; `cache.invalidate_all()` changes it |
| `shop:__load_lock:user:1` | its owner's token | the `Stampede.lock_for` lock while one caller loads `user:1` |
| `shop:__refresh_lock:user:1` | its owner's token | the lock for the single background refresh of `user:1` |
| `shop:__lock:report` | its owner's token | a lock taken by `locks.lock("report", ...)`, `try_lock` or `locked`, under the prefix `shop:` |
| `shop:__lock_slot:1:report` | its owner's token | the second holder of a lock of `max_holders`, then `__lock_slot:2:report` and so on; the first takes `__lock:report` |
| `shop:__rate_limit:sliding:100/60s:ip:1.2.3.4:w29400000` | a count, as text | a counter of a `SlidingWindow` of 100 calls per 60 seconds, one per fixed window: `w` and the number of the window, the Unix time divided by `per` |
| `shop:__rate_limit:fixed:5/60s/300s:login:ada` | a count, as text | the counter of a `FixedWindow` of 5 calls per 60 seconds, with a 300-second ban |

A lock lives for its `ttl` unless it's extended, and a counter of a limit lives for its window. The
counter of a tag of yours lives for 30 days, and one read in a thousand gives a tag of it 30 days
more, so a tag you use stays and one you forgot goes. When a counter is gone, the entries of its tag
are misses. The counters of `__all` and of a function have no TTL.

## Near caches

By default, `RedisPubSubBus` publishes on the channel `pashe:invalidation`. A message is JSON:

```json
{"keys": ["shop:user:1"]}
```

`{"keys": null}` drops every copy, as after a reconnect.

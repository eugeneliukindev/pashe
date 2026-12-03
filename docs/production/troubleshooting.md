# Troubleshooting

Find your symptom, and work down its list: the most common cause comes first. Before anything else, give the cache a
[`LoggingHook`](../concepts/hooks/logging.md). Most problems below show up there as a warning you didn't see.

## Every call is a `MISS`

Your function runs on every call, as if nothing were cached.

1. **The result isn't stored.** A [`Store(when=...)`](../concepts/cache/options/store.md#pick-the-results-to-store) refuses it, or it's
   larger than [`Store(max_bytes=...)`](../concepts/cache/options/store.md#leave-out-large-results).
2. **The codec can't write it.** The cache tells `on_error` with a `CodecError` and returns the result unstored. Check
   the return annotation: see [Types](../concepts/cache/codecs/types.md).
3. **The backend fails, and there's no fallback.** `on_error` gets a `BackendError` on every call. See
   [Fallback](../concepts/cache/fallback.md).
4. **The key changes on every call.** An argument's text differs each time, such as a `datetime.now()`. Name the parts
   that matter in a [`key`](../concepts/cache/key.md) template.
5. **You're inside `no_cache()`.** Every call loads there, on purpose. See [memo and no_cache](../concepts/memo.md).

[`StatsHook`](../concepts/hooks/stats.md) shows the status of every call, so you can see which one it is.

## A write doesn't reach another process

You invalidated a tag or set a value, and another process still answers with the old one.

1. **The processes don't share a backend.** A `MemoryBackend` lives in one process. Use Redis, Postgres, memcached or
   SQLite: see [Choosing a backend](../concepts/backends/index.md#choosing-a-backend).
2. **The caches have different prefixes.** Every process of a service needs the same `prefix`.
3. **The tag isn't the same.** `"user:{user_id}"` filled from one function and `"user:{id}"` from another are two tags.
   Use [`cache.format`](../concepts/cache/key.md#find-the-key-of-a-call) to see what a template gives.
4. **A near cache has no bus.** Its copies live out their `local_ttl`. See
   [Invalidation](../concepts/backends/near-cache-backend/invalidation/index.md).

## An old result comes back right after a write

1. **You invalidated before the commit.** A load that ran meanwhile read the old row and stored it again. Invalidate
   after the commit: see [Transactions](../concepts/cache/tags.md#transactions).
2. **A stale window answers.** That's what [`Stale`](../concepts/cache/options/stale.md) is for. A `get` never returns
   a stale result; a call does, while it refreshes.

## Calls hang while Redis is down

1. **The client has no `socket_timeout`.** Give it one, such as `1`.
2. **redis-py retries.** Turn it off: see [Survive a Redis outage](../recipes/outage.md).
3. **There's no breaker.** A [`CircuitBreaker`](../concepts/breakers/circuit-breaker.md) stops asking a server
   that's down.

## The backend keeps growing

1. **SQLite keeps entries with no TTL.** Give it [`max_entries`](../concepts/backends/sqlite-backend.md#bound-the-file).
2. **Postgres keeps expired rows.** Run [`delete_expired`](../concepts/backends/postgres-backend.md#remove-expired-rows) on a
   schedule.
3. **`invalidate_all` doesn't free space.** It makes entries misses; they stay until their TTL ends.
   [`delete_all`](../concepts/cache/tags.md#free-the-space) removes them.

## A result comes back as a `dict`

The function has no return annotation, or one the codec reads back as a `dict`, such as a dataclass under `JSONCodec`.
pashe refuses such a type when you decorate, unless there's no annotation at all. Annotate it, and pick a codec that
rebuilds it: see [Choosing a codec](../concepts/cache/codecs/index.md#choosing-a-codec).

## `OneProcessWarning` in tests

Your tests swap Redis for memory on purpose. Silence that one warning: see
[Testing](../concepts/testing.md#silence-the-warning-of-one-process).

## Still stuck?

See [Getting help](../deep-dive/help.md).

# Fallback

Redis goes down. What happens to your cached functions? They keep working: each call loads from
the source, and the error goes to `on_error`. But now every call hits the source.

!!! abstract "API Reference"

    [`Fallback`][pashe.options.Fallback]

## Which one to take

| You have | Take | See |
| --- | --- | --- |
| a Redis outage shouldn't send every call to the source | `fallback=Fallback(MemoryBackend())` | [`Fallback`](#fallback) |
| a Redis that's down makes every call wait for its timeout | `CircuitBreaker` given to `RedisBackend` | [Skip a failing backend](../breakers/circuit-breaker.md) |
| no Redis outage worth planning for, as with memory or SQLite | neither | |

## `Fallback`

A
[`Fallback`][pashe.options.Fallback] keeps those results for a while, so the source gets one load
per key and process instead of one per call:

=== "Sync"

    ```python hl_lines="39"
    --8<-- "staleness/fallback_sync.py"


    --8<-- "staleness/fallback_sync.use"
    ```

=== "Async"

    ```python hl_lines="41"
    --8<-- "staleness/fallback_async.py"


    --8<-- "staleness/fallback_async.use"
    ```

```text title="Who is asked"
 0 s   MISS       you --x  Redis   ---> memory ---> database    Ada
 1 s   FALLBACK   you --x  Redis   ---> memory                  Ada
31 s   MISS       you --x  Redis   ---> memory ---> database    Ada
```

1. While Redis answers, calls use it, and the fallback is left alone.
2. While Redis is down, a call looks in the fallback: the memory of its process.
3. On a miss there, it runs the function, and the fallback keeps the result for 30 seconds.

[Survive a Redis outage](../../recipes/outage.md) runs this with a Redis that is down.

### Values

It serves [values](values/index.md#failures) too.

### `ttl`

While Redis is down, `invalidate_tags` and `invalidate_all` can't reach the fallback. So a result
stays there for at most [`Fallback.ttl`][pashe.options.Fallback(ttl)], 30 seconds by default.
A longer TTL spares the source more; a shorter one means calls get old results for less time.

## Outages

Only a failure the same call might get past later: a lost connection or a timeout, a Redis
that loads its data, a cluster that moves slots or fails over, a full Redis, a SQLite file
another process holds too long. Those raise `BackendError`, and the cache works around them.
A refused login, a missing permission (`NOPERM`) or a command Redis rejects is not an
outage: no wait fixes it, so it reaches your call as the error of redis-py, or of sqlite3.

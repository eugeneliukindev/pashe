# A failing backend

Redis goes down. What happens to your cached functions? They keep working: each call loads from
the source, and the error goes to `on_error`. But now every call hits the source. A
[`Fallback`][pashe.options.Fallback] keeps those results for a while, so the source gets one load
per key and process instead of one per call:

=== "Sync"

    ```python
    --8<-- "staleness/fallback_sync.py"
    ```

=== "Async"

    ```python
    --8<-- "staleness/fallback_async.py"
    ```

```mermaid
flowchart LR
    subgraph p1["Process 1"]
        request(["a call"])
        fallback["fallback: the memory of the process, 30 s"]
    end
    subgraph shared["Redis: every process"]
        redis[("entries")]
    end
    source["the function"]
    request -- "Redis answers" --> redis
    request -. "Redis is down" .-> fallback
    fallback -- "miss" --> source
    classDef fromCache fill:#f7b500,color:#000000,stroke:#c98f00
    classDef fromSource fill:#2b5b84,color:#ffffff,stroke:#1f4466
    class redis,fallback fromCache
    class source fromSource
    style p1 fill:#2b5b8424,stroke:#2b5b84
    style shared fill:#f7b5002e,stroke:#c98f00
```

The fallback serves values you read and write by hand too: `get`, `set`, `get_many` and
`set_many` of [values](../caching/values.md) go to it while the backend fails, and the error goes to `on_error`. Without a fallback they raise
`BackendError`. `add` raises either way: a fallback in one process can't promise one write
across processes.

!!! warning "No invalidation reaches the fallback"

    While Redis is down, `invalidate_tags` and `invalidate_all` can't reach the fallback. So a result
    stays there for at most [`Fallback.ttl`][pashe.options.Fallback(ttl)], 30 seconds by default.
    A longer TTL spares the source more; a shorter one means calls get old results for less time.

!!! note "What counts as a backend that is down"

    Only a failure the same call might get past later: a lost connection or a timeout, a Redis
    that loads its data, a cluster that moves slots or fails over, a full Redis, a SQLite file
    another process holds too long. Those raise `BackendError`, and the cache works around them.
    A refused login, a missing permission (`NOPERM`) or a command Redis rejects is not an
    outage: no wait fixes it, so it reaches your call as the error of redis-py, or of sqlite3.

## Skip a backend that is down

Until Redis is back, every call waits for its connection's timeout before it loads. Two settings
cut that wait short: short client timeouts, and a
[`CircuitBreaker`][pashe.backends.CircuitBreaker] from `pashe.backends`. The breaker skips Redis
for a while once it has failed several times in a row:

=== "Sync"

    ```python hl_lines="10-11 13-14"
    --8<-- "backends/breaker_sync.py"
    ```

=== "Async"

    ```python hl_lines="10-11 13-14"
    --8<-- "backends/breaker_async.py"
    ```

| Calls | What happens |
| --- | --- |
| the first 5 while Redis is down | each waits for the client's timeout, then gets its result from the fallback or the source |
| the next ones, for 10 s | each skips Redis at once: [`CircuitOpenError`][pashe.errors.CircuitOpenError], a `BackendError`, goes to `on_error` |
| after 10 s | one call tries Redis: if Redis answers, the breaker closes; if it fails, the breaker opens for 10 s more |

Does a near cache use the same Redis? Give its bus the same breaker,
`RedisPubSubBus(client, breaker=breaker)`, so both skip Redis together. A hook hears when the
breaker opens and closes through `on_circuit`, so you can alert when Redis is down.

A backend takes any [`Breaker`][pashe.backends.Breaker] from `pashe.backends`. For another policy,
subclass it.

## Which to take

| You have | Take | See |
| --- | --- | --- |
| a Redis outage shouldn't send every call to the source | `fallback=Fallback(MemoryBackend())` | A failing backend |
| a Redis that's down makes every call wait for its timeout | `CircuitBreaker` given to `RedisBackend` | [Skip a backend that is down](#skip-a-backend-that-is-down) |
| no Redis outage worth planning for, as with memory or SQLite | neither | |

## Recap

- With no fallback, a call loads from the source while the backend is down.
- `Fallback` keeps those results for a while; a `CircuitBreaker` skips the backend meanwhile.
- Next: [Recommended setup](recommended.md).

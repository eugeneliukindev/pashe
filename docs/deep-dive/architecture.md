# Architecture

Every part of pashe on one diagram: what a call goes through, from your code to the bytes in the backend and back.
Read [How it works](../concepts.md) first: this page assumes its words.

```mermaid
flowchart TB
    code([your code])
    source[("source<br>a database, an API")]

    subgraph front [what you call]
        cached["@cache(...)<br>a function"]
        batch["@cache.batch(...)<br>many items at once"]
        values["cache.values(...)<br>data you write"]
    end

    subgraph proc [the cache: one process]
        key["key template and prefix<br>user:{user_id} -> shop:user:1"]
        policy["options<br>ttl, Stale, Stampede, Load, NotFound, Store"]
        loads["shared loads<br>one load per key"]
        limit["Load<br>max_at_once, timeout"]
        refresh["refresh in the background<br>while_revalidate, refresh_early"]
        fallback[("Fallback<br>results in memory while the backend is down")]
        hooks["hooks<br>logging, stats, Prometheus, OpenTelemetry, Sentry"]
    end

    subgraph bytes [a result as bytes]
        codec["codec<br>JSON, msgspec, Pydantic, meteorjson, pickle"]
        comp["compressor<br>Zstandard, LZ4, gzip<br>from min_bytes, if it gets smaller"]
        cipher["cipher<br>AES, bound to the key"]
        meta["entry<br>fresh until, stale until, tag versions, type shape"]
    end

    subgraph shared [the backend: every process over it]
        breaker{"CircuitBreaker<br>skips a backend that is down"}
        near["NearCacheBackend<br>hot copies in each process"]
        bus(["bus<br>Redis pub/sub, Postgres, NATS"])
        store[("memory, SQLite, Redis, Postgres, memcached<br>entries, tag versions, stampede locks")]
        extra["Locks, RateLimiter<br>over the same backend"]
    end

    code --> front
    front --> key --> policy
    policy -- "HIT, STALE" --> code
    policy -- "MISS" --> loads --> limit --> source
    policy -. "stale" .-> refresh -.-> source
    source -- "result" --> codec --> comp --> cipher --> meta
    meta --> breaker --> near --> store
    near <-. "keys changed" .-> bus
    store -. "the entry and its tag versions, in one read" .-> policy
    breaker -. "down" .-> fallback -.-> policy
    proc -. "statuses, errors" .-> hooks
    store --- extra
```

## A read

1. The [key](../concepts/cache/key.md) template fills from the arguments, and the cache puts its prefix in front.
2. One call to the backend reads the entry and the versions of its [tags](../concepts.md#tags).
   A near cache answers from its copy, if it has one.
3. The cipher decrypts the payload, the compressor expands it if it was compressed, and the codec builds the result
   by the return annotation. An entry of another type shape is a miss.
4. The [options](../concepts/cache/options/index.md) decide what the entry answers with now: a `HIT`, a stale
   result, or nothing.

## A load

1. Callers of one key in a process share one load. With `Stampede(lock_ttl=...)`, a lock in the backend shares it
   between processes.
2. `Load` caps how many loads run at once.
3. The function runs. A slow or failing one may answer from a stale window instead.
4. The result goes the other way: codec, compressor, cipher, then the entry with its times and tag versions.

## A backend that is down

1. A breaker stops calling it for a while, so calls don't wait on its timeout.
2. The [fallback](../concepts/cache/fallback.md) stores results in the memory of the process meanwhile.
3. Every call still answers, and the hooks hear of every error.

??? info "The modules under it"

    How these parts map to the modules of `pashe._internal`, and which layer may call which, is in
    [Contributing](contributing.md#how-the-engine-works).

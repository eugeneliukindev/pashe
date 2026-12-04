# Stampedes

When a popular key expires, every caller misses at the same moment, and they all ask the source. That's a stampede.
[`Stampede`][pashe.options.Stampede] keeps your source from getting the same load many times at once.

Give it to `Cache(...)` for every function of the cache, or to `@cache(...)` for one: see
[where each option goes](index.md#where-each-option-goes).

!!! note ""

    `share_loads` works in one process; `lock_ttl`, `refresh_early` and `jitter` in every process over the backend:
    see [Where each feature works](../../../concepts.md#where-each-feature-works).

## Basic usage

Give the function `lock_ttl`, and every process shares one load of a key:

=== "Sync"

    ```python
    from pashe.options import Stampede

    @cache(ttl=60, key="price:{product}", stampede=Stampede(lock_ttl=30))
    def get_price(product: str) -> int:
        row = fetch_one("SELECT price FROM products WHERE name = ?", product)
        return row["price"]
    ```

=== "Async"

    ```python
    from pashe.options import Stampede

    @cache(ttl=60, key="price:{product}", stampede=Stampede(lock_ttl=30))
    async def get_price(product: str) -> int:
        row = await fetch_one("SELECT price FROM products WHERE name = ?", product)
        return row["price"]
    ```

??? example "The whole example"

    === "Sync"

        ```python hl_lines="7-9 31 34"
        --8<-- "stampedes/lock_for_sync.py"

        --8<-- "stampedes/lock_for_sync.use"
        ```

    === "Async"

        ```python hl_lines="8-10 33-35 38"
        --8<-- "stampedes/lock_for_async.py"

        --8<-- "stampedes/lock_for_async.use"
        ```

## Share one load in a process

When several calls in one process miss the same key at the same time, they share one load. The
first call loads, and the others wait for it and get its result. This is on by default. Set
[`share_loads`][pashe.options.Stampede(share_loads)] to `False` to turn it off.

=== "share_loads=True, the default"

    ```mermaid
    ---
    config:
      sequence:
        mirrorActors: false
    ---
    sequenceDiagram
        participant c1 as call 1
        participant c2 as call 2
        participant cache@{ "type": "collections" }
        participant db@{ "type": "database", "alias": "database" }
        c1->>cache: 0 s, get_price("Kettle")
        cache->>db: SELECT
        c2->>cache: 1 s, get_price("Kettle")
        Note over c2: waits
        db-->>cache: 5 s, 40
        cache-->>c1: 40
        cache-->>c2: 40
    ```

=== "share_loads=False"

    ```mermaid
    ---
    config:
      sequence:
        mirrorActors: false
    ---
    sequenceDiagram
        participant c1 as call 1
        participant c2 as call 2
        participant cache@{ "type": "collections" }
        participant db@{ "type": "database", "alias": "database" }
        c1->>cache: 0 s, get_price("Kettle")
        cache->>db: SELECT
        c2->>cache: 1 s, get_price("Kettle")
        cache->>db: SELECT
        db-->>cache: 5 s, 40
        cache-->>c1: 40
        db-->>cache: 6 s, 40
        cache-->>c2: 40
    ```

The whole example:

=== "Sync"

    ```python hl_lines="5-7 29 32 39"
    --8<-- "stampedes/share_loads_sync.py"

    --8<-- "stampedes/share_loads_sync.use"
    ```

=== "Async"

    ```python hl_lines="7-9 32 35 42"
    --8<-- "stampedes/share_loads_async.py"

    --8<-- "stampedes/share_loads_async.use"
    ```

!!! warning "Callers of one load share one object"

    Copy a result before you change it, as [Functions](../cached.md#how-it-works) shows. If your callers change what the
    function returns, turn `share_loads` off for it.

## Share one load across processes

`share_loads` still leaves one load per process. With ten processes, that's ten loads. Take a
lock in the backend with [`lock_ttl`][pashe.options.Stampede(lock_ttl)], and you're down to one
load for all of them.

=== "with lock_ttl=30"

    ```mermaid
    ---
    config:
      sequence:
        mirrorActors: false
    ---
    sequenceDiagram
        box rgba(128, 128, 128, 0.1) process 1
            participant c1 as process 1
        end
        box rgba(128, 128, 128, 0.1) process 2
            participant c2 as process 2
        end
        participant cache@{ "type": "collections" }
        participant db@{ "type": "database", "alias": "database" }
        rect rgba(128, 128, 128, 0.1)
            Note over c1,db: process 1 holds the lock
            c1->>cache: 0 s, get_price("Kettle")
            cache->>db: SELECT
            c2->>cache: 1 s, get_price("Kettle")
            Note over c2: waits
            db-->>cache: 5 s, 40
            cache-->>c1: 40
            cache-->>c2: 40
        end
    ```

=== "without"

    ```mermaid
    ---
    config:
      sequence:
        mirrorActors: false
    ---
    sequenceDiagram
        box rgba(128, 128, 128, 0.1) process 1
            participant c1 as process 1
        end
        box rgba(128, 128, 128, 0.1) process 2
            participant c2 as process 2
        end
        participant cache@{ "type": "collections" }
        participant db@{ "type": "database", "alias": "database" }
        c1->>cache: 0 s, get_price("Kettle")
        cache->>db: SELECT
        c2->>cache: 1 s, get_price("Kettle")
        cache->>db: SELECT
        db-->>cache: 5 s, 40
        cache-->>c1: 40
        db-->>cache: 6 s, 40
        cache-->>c2: 40
    ```

`lock_ttl` is the longest time the lock is held. If a process dies while it holds the lock, the
lock frees itself after that time. Set it higher than your slowest load.

!!! failure "Don't: set lock_ttl shorter than the load"

    ```python hl_lines="3-5 7 21"
    --8<-- "mistakes/short_lock_ttl_wrong.py"

    --8<-- "mistakes/short_lock_ttl_wrong.use"
    ```

!!! success "Do: set it longer than the slowest load"

    ```python hl_lines="3-5 7 21"
    --8<-- "mistakes/short_lock_ttl_right.py"

    --8<-- "mistakes/short_lock_ttl_right.use"
    ```

## Refresh before the TTL ends

Even a key you read all the time expires, and the calls right after that miss or get a stale
result. With [`refresh_early`][pashe.options.Stampede(refresh_early)], pashe refreshes the
result while it's still fresh. Here, calls in its last 10 seconds get it right away, as a HIT, and
one caller refreshes it in the background.

=== "Sync"

    ```python hl_lines="4-6 28 31"
    --8<-- "stampedes/refresh_early_sync.py"

    --8<-- "stampedes/refresh_early_sync.use"
    ```

=== "Async"

    ```python hl_lines="6-8 31 34"
    --8<-- "stampedes/refresh_early_async.py"

    --8<-- "stampedes/refresh_early_async.use"
    ```

A key read before and after its TTL ends:

=== "with refresh_early=10"

    ```mermaid
    ---
    config:
      sequence:
        mirrorActors: false
    ---
    sequenceDiagram
        participant code as your code
        participant cache@{ "type": "collections" }
        participant db@{ "type": "database", "alias": "database" }
        code->>cache: 0 s, get_price("Kettle")
        cache->>db: SELECT
        db-->>cache: 40
        cache-->>code: 40
        Note over code,db: 50 s, refresh_early=10 begins
        code->>cache: 55 s, get_price("Kettle")
        cache-->>code: 40
        cache-)db: SELECT, in the background
        db--)cache: 40
        Note over code,db: 60 s, ttl=60 ends
        code->>cache: 61 s, get_price("Kettle")
        cache-->>code: 40
    ```

=== "without"

    ```mermaid
    ---
    config:
      sequence:
        mirrorActors: false
    ---
    sequenceDiagram
        participant code as your code
        participant cache@{ "type": "collections" }
        participant db@{ "type": "database", "alias": "database" }
        code->>cache: 0 s, get_price("Kettle")
        cache->>db: SELECT
        db-->>cache: 40
        cache-->>code: 40
        code->>cache: 55 s, get_price("Kettle")
        cache-->>code: 40
        Note over code,db: 60 s, ttl=60 ends
        code->>cache: 61 s, get_price("Kettle")
        cache->>db: SELECT
        db-->>cache: 40
        cache-->>code: 40
    ```

The refresh holds a lock in the backend, so only one process refreshes a key at a time. If a refresh
fails, the error goes to `on_error`. The old result is still returned until its TTL ends, and
after that `Stale` decides.

If nobody reads the key in those last seconds, it expires as usual.

!!! tip "Or let an old result answer"

    With `refresh_early` no call ever gets a result past its TTL, and the price is a load a little more often.
    [`Stale(while_revalidate=...)`](stale.md#answer-at-once-while-it-refreshes) loads less, and answers with a stale
    result.

### Let pashe pick the moment

How early should `refresh_early` start? It depends on how long the load takes, and you pick it for
each function. Give it [`XFetch`][pashe.options.XFetch] instead of a number, and it picks the
moment for you. A call refreshes in the background with a chance that grows as the TTL comes close, sooner
for a slow load. A [`beta`][pashe.options.XFetch(beta)] of `1` is the paper's choice, and more refreshes earlier.

??? info "How XFetch picks the moment"

    It follows the paper of Vattani et al., VLDB 2015. Each entry stores how long its load took, and a call refreshes
    when:

    ```text
    refresh when  now - load_seconds * beta * ln(random())  >=  the end of the TTL
    ```

    One of the calls in the last moments refreshes, and the processes don't all pick the same moment. A result set by
    hand took no load, so it refreshes at the TTL.

=== "Sync"

    ```python hl_lines="4-6 28 31"
    --8<-- "stampedes/xfetch_sync.py"

    --8<-- "stampedes/xfetch_sync.use"
    ```

=== "Async"

    ```python hl_lines="6-8 31 34"
    --8<-- "stampedes/xfetch_async.py"

    --8<-- "stampedes/xfetch_async.use"
    ```

## Spread the expiries

Entries stored together, say after a deploy or a cold start, also expire together. Then your
source gets all their loads at once. [`jitter`][pashe.options.Stampede(jitter)] gives each entry a
TTL of its own, a little shorter or longer. It applies to the TTL of `NotFound` too.

With `jitter=0.1` and `ttl=60`, an entry lives between 54 and 66 seconds. Entries stored together
now refresh over 12 seconds instead of all in the same moment.

=== "Sync"

    ```python hl_lines="4-6 28 31"
    --8<-- "stampedes/jitter_sync.py"

    --8<-- "stampedes/jitter_sync.use"
    ```

=== "Async"

    ```python hl_lines="6-8 31 34"
    --8<-- "stampedes/jitter_async.py"

    --8<-- "stampedes/jitter_async.use"
    ```

## Batches

A [batch](../batch.md) takes every option per item, but `share_loads`:

- `refresh_early` refreshes the items a call finds due, in one load in the background.
- `lock_ttl` locks each missing item with no stale result before the load. A batch that waited for another process's
  lock reads what it stored, and loads only what is still missing. The locks are taken in the order of their keys, so
  two batches never wait for each other.

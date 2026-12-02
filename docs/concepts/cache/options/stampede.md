# Stampede

[`Stampede`][pashe.options.Stampede] keeps your source from getting the same load many times at once.

Give it to `Cache(...)` for every function of the cache, or to `@cache(...)` for one: see
[where each option goes](index.md#where-each-option-goes).

!!! note ""

    `share_loads` works in one process; `lock_ttl`, `refresh_early` and `jitter` in every process over the backend.

## Basic usage

When a popular key expires, every caller misses at the same moment, and they all ask the source. That's a stampede.
In one process pashe makes it one load, with nothing to set: the first call loads, and the others wait for its result:

```text title="share_loads=False"
time      call 1          call 2                      @cache             database
            |               |                           |                   |
0 s         |----------- get_price("Kettle") ---------->|----- SELECT ----->|
1 s         |               |--- get_price("Kettle") -->|----- SELECT ----->|
            |               |                           |                   |
            |               |                           |                   |
5 s         |<------------------- 40 -------------------|<------- 40 -------|
            |               |                           |                   |
6 s         |               |<----------- 40 -----------|<------- 40 -------|
```

```text title="share_loads=True, the default"
time      call 1          call 2                      @cache             database
            |               |                           |                   |
0 s         |----------- get_price("Kettle") ---------->|----- SELECT ----->|
1 s         |               |--- get_price("Kettle") -->|                   |
            |             waits                         |                   |
            |               |                           |                   |
5 s         |<------------------- 40 -------------------|<------- 40 -------|
            |               |<----------- 40 -----------|                   |
6 s         |               |                           |                   |
```

Ten processes are still ten loads. Give the function `lock_ttl`, and the processes share a load too:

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

```text title="without"
time    process 1       process 2                     @cache             database
            |               |                           |                   |
0 s         |----------- get_price("Kettle") ---------->|----- SELECT ----->|
1 s         |               |--- get_price("Kettle") -->|----- SELECT ----->|
            |               |                           |                   |
            |               |                           |                   |
5 s         |<------------------- 40 -------------------|<------- 40 -------|
            |               |                           |                   |
6 s         |               |<----------- 40 -----------|<------- 40 -------|
```

```text title="with lock_ttl=30"
time    process 1       process 2                     @cache             database
            |               |                           |                   |
0 s         |----------- get_price("Kettle") ---------->|----- SELECT ----->|
1 s         |               |--- get_price("Kettle") -->|                   |
            |             waits                         |                   |
            |               |                           |                   |
5 s         |<------------------- 40 -------------------|<------- 40 -------|
            |               |<----------- 40 -----------|                   |
6 s         |               |                           |                   |
```

??? example "The whole example"

    === "Sync"

        ```python hl_lines="9 34"
        --8<-- "stampedes/lock_for_sync.py"

        --8<-- "stampedes/lock_for_sync.use"
        ```

    === "Async"

        ```python hl_lines="10 38"
        --8<-- "stampedes/lock_for_async.py"

        --8<-- "stampedes/lock_for_async.use"
        ```

## Parameters

| Parameter | Default | Change it when |
| --- | --- | --- |
| [`share_loads`](#share_loads) | on | calls of a key must not get one object |
| [`lock_ttl`](#lock_ttl) | 0, off | many processes miss one key at once |
| [`refresh_early`](#refresh_early) | 0, off | a key read often should never go stale |
| [`jitter`](#jitter) | 0, off | many keys stored together expire together |

### `share_loads`

When several calls in one process miss the same key at the same time, they share one load. The
first call loads, and the others wait for it and get its result. This is on by default. Set
[`share_loads`][pashe.options.Stampede(share_loads)] to `False` to turn it off.

=== "Sync"

    ```python hl_lines="7 32 39"
    --8<-- "stampedes/share_loads_sync.py"

    --8<-- "stampedes/share_loads_sync.use"
    ```

=== "Async"

    ```python hl_lines="9 35 42"
    --8<-- "stampedes/share_loads_async.py"

    --8<-- "stampedes/share_loads_async.use"
    ```

#### Shared objects

Everyone who waited for the same load gets the same object. Copy a result before you change
it. If your callers change what the function returns, turn `share_loads` off for it.

### `lock_ttl`

`share_loads` still leaves one load per process. With ten processes, that's ten loads. Take a
lock in the backend with [`lock_ttl`][pashe.options.Stampede(lock_ttl)], and you're down to one
load for all of them.

#### Lock time

`lock_ttl` is the longest time the lock is held. If a process dies while it holds the lock, the
lock frees itself after that time. Set it higher than your slowest load.

### `refresh_early`

Even a key you read all the time expires, and the calls right after that miss or get a stale
result. With [`refresh_early`][pashe.options.Stampede(refresh_early)], pashe refreshes the
result while it's still fresh. Here, calls in its last 10 seconds get it right away, as a HIT, and
one caller refreshes it in the background.

=== "Sync"

    ```python hl_lines="6 31"
    --8<-- "stampedes/refresh_early_sync.py"

    --8<-- "stampedes/refresh_early_sync.use"
    ```

=== "Async"

    ```python hl_lines="8 34"
    --8<-- "stampedes/refresh_early_async.py"

    --8<-- "stampedes/refresh_early_async.use"
    ```

```text title="without"
time      your code                     @cache                 database
              |                           |                       |
0 s           |--- get_price("Kettle") -->|------- SELECT ------->|
              |<----------- 40 -----------|<--------- 40 ---------|
              |                           |                       |
50 s          |                           |                       |
              |                           |                       |
55 s          |--- get_price("Kettle") -->|                       |
              |<----------- 40 -----------|                       |
              |                           |                       |
              |                           |                       |
60 s      ======================== ttl=60 ends ========================
              |                           |                       |
61 s          |--- get_price("Kettle") -->|------- SELECT ------->|
              |<----------- 40 -----------|<--------- 40 ---------|
```

```text title="with refresh_early=10"
time      your code                     @cache                 database
              |                           |                       |
0 s           |--- get_price("Kettle") -->|------- SELECT ------->|
              |<----------- 40 -----------|<--------- 40 ---------|
              |                           |                       |
50 s      ================== refresh_early=10 begins ==================
              |                           |                       |
55 s          |--- get_price("Kettle") -->|                       |
              |<----------- 40 -----------|....... SELECT .......>|
              |                           |<......... 40 .........|
              |                           |                       |
60 s      ======================== ttl=60 ends ========================
              |                           |                       |
61 s          |--- get_price("Kettle") -->|                       |
              |<----------- 40 -----------|                       |
```

#### Failures

The refresh holds a lock in the backend, so only one process refreshes a key at a time. If a refresh
fails, the error goes to `on_error`. The old result is still returned until its TTL ends, and
after that `Stale` decides.

If nobody reads the key in those last seconds, it expires as usual. Compare this with
`Stale(while_revalidate=...)`: here no call ever gets a result past its TTL. The price is a load a
little more often.

#### `XFetch`

Which window fits `refresh_early`? It depends on how long the load takes, and you pick it for
each function. Give it [`XFetch`][pashe.options.XFetch] instead of a number, and it picks the
moment for you, as the paper says (Vattani et al., VLDB 2015). Each entry stores how long its load
took. A call refreshes it in the background with a chance that grows as the TTL comes close, sooner
for a slow load.

```text
refresh when  now - load_seconds * beta * ln(random())  >=  the end of the TTL
```

A [`beta`][pashe.options.XFetch(beta)] of `1` is the paper's choice, and more refreshes earlier. One of the
calls in the last
moments refreshes, and the processes don't all pick the same moment. A result set by hand took no
load, so it refreshes at the TTL.

=== "Sync"

    ```python hl_lines="6 31"
    --8<-- "stampedes/xfetch_sync.py"

    --8<-- "stampedes/xfetch_sync.use"
    ```

=== "Async"

    ```python hl_lines="8 34"
    --8<-- "stampedes/xfetch_async.py"

    --8<-- "stampedes/xfetch_async.use"
    ```

### `jitter`

Entries stored together, say after a deploy or a cold start, also expire together. Then your
source gets all their loads at once. [`jitter`][pashe.options.Stampede(jitter)] gives each entry a
TTL of its own, a little shorter or longer. It applies to the TTL of `NotFound` too.

With `jitter=0.1` and `ttl=60`, an entry lives between 54 and 66 seconds. Entries stored together
now refresh over 12 seconds instead of all in the same moment.

=== "Sync"

    ```python hl_lines="6 31"
    --8<-- "stampedes/jitter_sync.py"

    --8<-- "stampedes/jitter_sync.use"
    ```

=== "Async"

    ```python hl_lines="8 34"
    --8<-- "stampedes/jitter_async.py"

    --8<-- "stampedes/jitter_async.use"
    ```

## Batches

A [batch](../batch.md) takes `jitter`, but it refuses `lock_ttl` and
`refresh_early`. Why? A batch waits for its own load and never loads in the background.

## Where it works

Some options work in the memory of one process. Others hold a lock in the backend, so they cover
every process that uses it: see [Where each feature works](../../../choosing.md#where-each-feature-works). How
many loads run at once, and for how long, is [Load](load.md).

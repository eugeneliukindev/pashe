# Stampede

[`Stampede`][pashe.options.Stampede] keeps your source from getting the same load many times at once.

## Basic usage

When a popular key expires, every caller misses at the same moment, and they all ask the source. That's a stampede.
In one process pashe makes it one load, with nothing to set: the first call loads, and the others wait for its result:

```text title="Timeline"
share_loads=False
request 1  [ SELECT ========]       MISS 40
request 2    [ SELECT ========]     MISS 40
request 3      [ SELECT ========]   MISS 40: 3 queries

share_loads=True, the default
request 1  [ SELECT ========]       MISS 40
request 2    [ waits .......]       40 of request 1
request 3      [ waits .....]       40 of request 1: 1 query
-----------+----------------+---------------> s
           0                0.2
```

Ten processes are still ten loads. Give the function `lock_for`, and the processes share a load too:

=== "Sync"

    ```python
    @cache(ttl=60, key="price:{product}", stampede=Stampede(lock_for=5))
    def get_price(product: str) -> int:
        row = fetch_one("SELECT price FROM products WHERE name = ?", product)
        return row["price"]
    ```

=== "Async"

    ```python
    @cache(ttl=60, key="price:{product}", stampede=Stampede(lock_for=5))
    async def get_price(product: str) -> int:
        row = await fetch_one("SELECT price FROM products WHERE name = ?", product)
        return row["price"]
    ```

```text title="Timeline"
without lock_for
process 1  [ SELECT ============]     MISS 40
process 2    [ SELECT ============]   MISS 40: 2 queries

with lock_for=5
process 1  [ SELECT ============]     MISS 40: holds the lock
process 2    [ waits ...........]     HIT 40: 1 query
-----------+--------------------+-------------> s
           0                    0.5
```

??? example "The whole example"

    === "Sync"

        ```python hl_lines="34"
        --8<-- "stampedes/lock_for_sync.py"

        --8<-- "stampedes/lock_for_sync.use"
        ```

    === "Async"

        ```python hl_lines="38"
        --8<-- "stampedes/lock_for_async.py"

        --8<-- "stampedes/lock_for_async.use"
        ```

## Parameters

`Stampede` takes:

- [`share_loads`][pashe.options.Stampede(share_loads)]: calls of one process share a load. See [In one
  process](#in-one-process).
- [`lock_for`][pashe.options.Stampede(lock_for)]: processes share a load. See [Between processes](#between-processes).
- [`refresh_early`][pashe.options.Stampede(refresh_early)]: refreshes before the TTL ends. See [Before the
  end](#before-the-end).
- [`jitter`][pashe.options.Stampede(jitter)]: entries end apart. See [Apart in time](#apart-in-time).

[`XFetch`][pashe.options.XFetch], for `refresh_early`, takes:

- [`beta`][pashe.options.XFetch(beta)]: how early. See [At random moments](#at-random-moments).

## In one process

When several calls in one process miss the same key at the same time, they share one load. The
first call loads, and the others wait for it and get its result. This is on by default. Set
[`share_loads`][pashe.options.Stampede(share_loads)] to `False` to turn it off.

=== "Sync"

    ```python hl_lines="32 39"
    --8<-- "stampedes/share_loads_sync.py"

    --8<-- "stampedes/share_loads_sync.use"
    ```

=== "Async"

    ```python hl_lines="35 42"
    --8<-- "stampedes/share_loads_async.py"

    --8<-- "stampedes/share_loads_async.use"
    ```

### Shared objects

Everyone who waited for the same load gets the same object. Copy a result before you change
it. If your callers change what the function returns, turn `share_loads` off for it.

## Between processes

`share_loads` still leaves one load per process. With ten processes, that's ten loads. Take a
lock in the backend with [`lock_for`][pashe.options.Stampede(lock_for)], and you're down to one
load for all of them.

### Lock time

`lock_for` is the longest time the lock is held. If a process dies while it holds the lock, the
lock frees itself after that time. Set it higher than your slowest load.

## Before the end

Even a key you read all the time expires, and the calls right after that miss or get a stale
result. With [`refresh_early`][pashe.options.Stampede(refresh_early)], pashe refreshes the
result while it's still fresh. Here, calls in its last 10 seconds get it right away, as a HIT, and
one caller refreshes it in the background.

=== "Sync"

    ```python hl_lines="31"
    --8<-- "stampedes/refresh_early_sync.py"

    --8<-- "stampedes/refresh_early_sync.use"
    ```

=== "Async"

    ```python hl_lines="34"
    --8<-- "stampedes/refresh_early_async.py"

    --8<-- "stampedes/refresh_early_async.use"
    ```

```text title="Timeline"
without    request 1     request 2     request 3
cache      empty         40            ended
SQL        SELECT                      SELECT
result     MISS 40       HIT 40        MISS 40

with it    request 1     request 2     request 3
cache      empty         40            40, new
SQL        SELECT        SELECT
                         (background)
result     MISS 40       HIT 40        HIT 40
-----------+-------------+-------------+-------------> s
           0             55            61
```

### Failures

The refresh holds a lock in the backend, so only one process refreshes a key at a time. If a refresh
fails, the error goes to `on_error`. The old result is still returned until its TTL ends, and
after that `Stale` decides.

If nobody reads the key in those last seconds, it expires as usual. Compare this with
`Stale(while_revalidate=...)`: here no call ever gets a result past its TTL. The price is a load a
little more often.

## At random moments

Which window fits `refresh_early`? It depends on how long the load takes, and you pick it for
each function. Give it [`XFetch`][pashe.options.XFetch] instead of a number, and it picks the
moment for you, as the paper says (Vattani et al., VLDB 2015). Each entry keeps how long its load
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

    ```python hl_lines="31"
    --8<-- "stampedes/xfetch_sync.py"

    --8<-- "stampedes/xfetch_sync.use"
    ```

=== "Async"

    ```python hl_lines="34"
    --8<-- "stampedes/xfetch_async.py"

    --8<-- "stampedes/xfetch_async.use"
    ```

## Apart in time

Entries stored together, say after a deploy or a cold start, also expire together. Then your
source gets all their loads at once. [`jitter`][pashe.options.Stampede(jitter)] gives each entry a
TTL of its own, a little shorter or longer. It applies to the TTL of `Negative` too.

With `jitter=0.1` and `ttl=60`, an entry lives between 54 and 66 seconds. Entries stored together
now refresh over 12 seconds instead of all in the same moment.

=== "Sync"

    ```python hl_lines="31"
    --8<-- "stampedes/jitter_sync.py"

    --8<-- "stampedes/jitter_sync.use"
    ```

=== "Async"

    ```python hl_lines="34"
    --8<-- "stampedes/jitter_async.py"

    --8<-- "stampedes/jitter_async.use"
    ```

## Batches

A [batch](../cache/batch.md) takes `jitter`, but it refuses `lock_for` and
`refresh_early`. Why? A batch waits for its own load and never loads in the background.

## Where it works

Some options work in the memory of one process. Others hold a lock in the backend, so they cover
every process that uses it: see [Where each feature works](../operations/choosing.md#where-each-feature-works). How
many loads run at once, and for how long, is [Load](load.md).

## Which refresh to take

| Option | When it acts | What a call gets |
| --- | --- | --- |
| `Stampede(refresh_early=10)` | in the last 10 seconds of the `ttl` | a fresh result, and a refresh runs |
| `Stampede(refresh_early=XFetch())` | before the end of the `ttl`, by chance | a fresh result, and one call refreshes |
| [`Stale(while_revalidate=30)`](stale.md#while-it-refreshes) | in the 30 seconds after the `ttl` | a stale result, and a refresh runs |
| `Stampede(jitter=0.1)` | when the entry is stored | nothing different: its `ttl` is up to 10% shorter or longer |

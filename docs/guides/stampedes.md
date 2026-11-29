# Stampede protection

When a popular key expires, every caller misses at the same moment, and they all ask the source.
That's a stampede. [`Stampede`][pashe.options.Stampede], from `pashe.options`, keeps your source
from getting all those calls at once. You can:

- [share a load](#sharing-a-load-within-a-process) inside a process;
- [lock it](#locking-a-load-across-processes) across processes;
- [limit how many loads](#limiting-loads-at-once) run at once, with `Load`;
- [reload a key](#reload-before-the-ttl) before its TTL ends, in a window you pick or as
  [XFetch](#reload-early-by-chance) says;
- [spread out when entries expire](#spreading-out-when-entries-expire) if they were stored together.

A [batch](caching/batches.md) takes `jitter` and `Load`, but it refuses `lock_for` and
`revalidate_early`. Why? A batch waits for its own load and never loads in the background.

Some options work in the memory of one process. Others hold a lock in the backend, so they cover
every process that uses it: see [Where each feature works](choosing.md#where-each-feature-works).

## Sharing a load within a process

When several calls in one process miss the same key at the same time, they share one load. The
first call loads, and the others wait for it and get its result. This is on by default. Set
[`share_loads`][pashe.options.Stampede(share_loads)] to `False` to turn it off.

=== "Sync"

    ```python hl_lines="14 19"
    --8<-- "stampedes/share_loads_sync.py:show"
    ```

=== "Async"

    ```python hl_lines="14 19"
    --8<-- "stampedes/share_loads_async.py:show"
    ```

```mermaid
sequenceDiagram
    box rgba(43,91,132,0.14) Process 1
        participant A as Call 1
        participant B as Call 2
    end
    participant DB as Source
    A->>DB: miss, load
    B->>A: miss, wait for its load
    DB-->>A: result
    A-->>B: the same result
    Note over DB: one load
```

!!! warning "Callers that wait together get one object"

    Everyone who waited for the same load gets the same object. Copy a result before you change
    it. If your callers change what the function returns, turn `share_loads` off for it.

## Locking a load across processes

`share_loads` still leaves one load per process. With ten processes, that's ten loads. Take a
lock in the backend with [`lock_for`][pashe.options.Stampede(lock_for)], and you're down to one
load for all of them.

=== "Sync"

    ```python hl_lines="17"
    --8<-- "stampedes/lock_for_sync.py:show"
    ```

=== "Async"

    ```python hl_lines="17"
    --8<-- "stampedes/lock_for_async.py:show"
    ```

```mermaid
sequenceDiagram
    box rgba(43,91,132,0.14) Process 1
        participant A as Calls
    end
    box rgba(0,150,136,0.14) Process 2
        participant B as Calls
    end
    box rgba(247,181,0,0.18) Redis: every process
        participant R as Redis
    end
    participant DB as Source
    A->>R: miss, take the lock, held at most lock_for
    B->>R: miss, the lock is taken: wait
    A->>DB: load
    A->>R: store, release the lock
    R-->>B: the stored result
    Note over DB: one load for every process
```

`lock_for` is the longest time the lock is held. If a process dies while it holds the lock, the
lock frees itself after that time. Set it higher than your slowest load.

## Limiting loads at once

Some sources can only handle so many requests at once. [`Load`][pashe.options.Load] sets how much
a load may cost the source, apart from `Stampede`: its
[`max_at_once`][pashe.options.Load(max_at_once)] limits how many loads one function runs at the
same time in one process, whatever their keys.

=== "Sync"

    ```python hl_lines="14"
    --8<-- "stampedes/max_at_once_sync.py:show"
    ```

=== "Async"

    ```python hl_lines="14"
    --8<-- "stampedes/max_at_once_async.py:show"
    ```

```mermaid
sequenceDiagram
    box rgba(43,91,132,0.14) Process 1
        participant C as get_report(1), (2), (3)
    end
    participant DB as Source
    C->>DB: load 1
    C->>DB: load 2
    Note over C: 3 waits for a slot, or a stale result answers it
    DB-->>C: report 1
    C->>DB: load 3, in the freed slot
```

A call over `max_at_once` waits for a free place. If there's a stale result for it, the call returns
that result right away instead, and your hooks get an `OverloadedError`. On `AsyncCache`,
[`timeout`][pashe.options.Load(timeout)] bounds that wait and the load together: see
[A load that hangs](stale.md#a-load-that-hangs).

## Reload before the TTL

Even a key you read all the time expires, and the calls right after that miss or get a stale
result. With [`revalidate_early`][pashe.options.Stampede(revalidate_early)], pashe reloads the
result while it's still fresh. Here, calls in its last 10 seconds get it right away, as a HIT, and
one caller reloads it in the background.

=== "Sync"

    ```python hl_lines="14"
    --8<-- "stampedes/revalidate_early_sync.py:show"
    ```

=== "Async"

    ```python hl_lines="14"
    --8<-- "stampedes/revalidate_early_async.py:show"
    ```

<div class="pashe-timeline">
<div class="pashe-timeline__fresh" style="flex: 50" data-start="0"><b>HIT</b><br>fresh</div>
<div class="pashe-timeline__fresh" style="flex: 10" data-start="50 s"><b>HIT</b><br>at once, a reload in the background</div>
<div class="pashe-timeline__fresh" style="flex: 60" data-start="60 s"><b>HIT</b><br>the reloaded result, fresh for 60 s more</div>
</div>

The reload holds a lock in the backend, so only one process reloads a key at a time. If a reload
fails, the error goes to `on_error`. The old result is still returned until its TTL ends, and
after that `Stale` decides.

If nobody reads the key in those last seconds, it expires as usual. Compare this with
`Stale(while_revalidate=...)`: here no call ever gets a result past its TTL. The price is a load a
little more often.

## Reload early by chance

Which window fits `revalidate_early`? It depends on how long the load takes, and you pick it for
each function. Give it [`XFetch`][pashe.options.XFetch] instead of a number, and it picks the
moment for you, as the paper says (Vattani et al., VLDB 2015). Each entry keeps how long its load
took. A call reloads it in the background with a chance that grows as the TTL comes close, sooner
for a slow load:

```text
reload when  now - load_seconds * beta * ln(random())  >=  the end of the TTL
```

=== "Sync"

    ```python hl_lines="14"
    --8<-- "stampedes/xfetch_sync.py:show"
    ```

=== "Async"

    ```python hl_lines="14"
    --8<-- "stampedes/xfetch_async.py:show"
    ```

A `beta` of `1` is the paper's choice, and more reloads earlier. One of the calls in the last
moments reloads, and the processes don't all pick the same moment. A result set by hand took no
load, so it reloads at the TTL.

## Spreading out when entries expire

Entries stored together, say after a deploy or a cold start, also expire together. Then your
source gets all their loads at once. [`jitter`][pashe.options.Stampede(jitter)] gives each entry a
TTL of its own, a little shorter or longer. It applies to the TTL of `Negative` too.

=== "Sync"

    ```python hl_lines="14"
    --8<-- "stampedes/jitter_sync.py:show"
    ```

=== "Async"

    ```python hl_lines="14"
    --8<-- "stampedes/jitter_async.py:show"
    ```

<div class="pashe-timeline">
<div class="pashe-timeline__fresh" style="flex: 54" data-start="0"><b>HIT</b><br>every entry is fresh</div>
<div class="pashe-timeline__stale" style="flex: 12" data-start="54 s"><b>MISS</b><br>one entry after another expires</div>
<div class="pashe-timeline__source" data-start="66 s"><b>every entry</b><br>has expired</div>
</div>

With `jitter=0.1` and `ttl=60`, an entry lives between 54 and 66 seconds. Entries stored together
now reload over 12 seconds instead of all in the same moment.

# Load

[`Stampede`](stampede.md) makes the callers of one key share a load. But a source can still drown
in loads of different keys, or hang on one of them. Let's say how much a load may cost.
[`Load`][pashe.options.Load] takes two options: how many loads run at once, and how long a call
waits for one.

## Loads at once

Some sources can only handle so many requests at once, such as a database with a pool of ten
connections. [`max_at_once`][pashe.options.Load(max_at_once)] limits how many loads one function
runs at the same time in one process, whatever their keys:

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
    Note over C: 3 waits for a place, or a stale result answers it
    DB-->>C: report 1
    C->>DB: load 3, in the freed place
```

A call over the limit waits for a free place. If there's a stale result for it, the call returns
that result right away instead, and your hooks get an `OverloadedError`. A batch counts as one
load. The limit is per process: eight workers with `max_at_once=10` send up to 80 loads at once.

## A load that hangs

`Stale(if_slow=...)` answers a slow call, but the load still runs to its end. A source that hangs
holds a task, and a place of `max_at_once`, for as long as it hangs. Give the call a hard limit
with [`timeout`][pashe.options.Load(timeout)]:

```python hl_lines="16"
--8<-- "stampedes/timeout_async.py:show"
```

`timeout` counts the wait for a place and the load together. A call past it has its load
cancelled and raises [`LoadTimeoutError`][pashe.errors.LoadTimeoutError], with the `key` and the
`timeout_seconds` as its fields. `Stale(if_error=...)` answers it as any other error of the load.

!!! warning "Only `AsyncCache` takes a timeout"

    A `def` load can't be stopped from outside its thread, so `Cache` refuses a `timeout` when you
    decorate the function.

## Recap

- `Load(max_at_once=...)` keeps a function from taking the whole source.
- `Load(timeout=...)` bounds a call of `AsyncCache`: its wait and its load.
- Next: [Store](store.md), which results are worth keeping.

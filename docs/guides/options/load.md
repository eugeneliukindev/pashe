# Load

[`Load`][pashe.options.Load] limits what a load may cost the source.
[`Stampede`](stampede.md) makes the callers of one key share a load. But a source can still drown
in loads of different keys, or hang on one of them. Let's say how much a load may cost.
`Load` takes two options: how many loads run at once, and how long a call
waits for one.

## Parameters

### `max_at_once`

Some sources can only handle so many requests at once, such as a database with a pool of ten
connections. [`max_at_once`][pashe.options.Load(max_at_once)] limits how many loads one function
runs at the same time in one process, whatever their keys.

=== "Sync"

    ```python hl_lines="32"
    --8<-- "stampedes/max_at_once_sync.py"

    --8<-- "stampedes/max_at_once_sync.use"
    ```

=== "Async"

    ```python hl_lines="35"
    --8<-- "stampedes/max_at_once_async.py"

    --8<-- "stampedes/max_at_once_async.use"
    ```

```text title="Who is asked"
0.0 s   call 1   you ---> cache ---> database    its report, after 0.2 s
0.0 s   call 2   you ---> cache                  waits for call 1
0.2 s   call 2            cache ---> database    its report, after 0.2 s
```

#### Over the limit

A call over the limit waits for a free place. If there's a stale result for it, the call returns
that result right away instead, and your hooks get an `OverloadedError`. A batch counts as one
load.

#### Processes

The limit is per process: eight workers with `max_at_once=10` send up to 80 loads at once.

### `timeout`

`Stale(if_slow=...)` answers a slow call, but the load still runs to its end. A source that hangs
holds a task, and a place of `max_at_once`, for as long as it hangs. Give the call a hard limit
with [`timeout`][pashe.options.Load(timeout)].

```python hl_lines="16"
--8<-- "stampedes/timeout_async.py"
```

`timeout` counts the wait for a place and the load together. A call past it has its load
cancelled and raises [`LoadTimeoutError`][pashe.errors.LoadTimeoutError], with the `key` and the
`timeout_seconds` as its fields. `Stale(if_error=...)` answers it as any other error of the load.

!!! warning "Only `AsyncCache` takes a timeout"

    A `def` load can't be stopped from outside its thread, so `Cache` refuses a `timeout` when you
    decorate the function.

# Load

[`Load`][pashe.options.Load] limits what a load may cost the source.

| | |
| --- | --- |
| Import | `from pashe.options import Load` |
| Needs | a function under [`@cache`](../cached.md), [`@cache.batch`](../batch.md) or [values](../values.md) |

## Basic usage

[`Stampede`](stampede.md) makes the callers of one key share a load. But a source can still drown in loads of different
keys, such as a database with a pool of ten connections. Say how many may run at once:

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

```text title="without"
time      call 1          call 2                      @cache             database
            |               |                           |                   |
0 s         |----------- get_report("done") ----------->|----- SELECT ----->|
            |               |-- get_report("pending") ->|----- SELECT ----->|
            |               |                           |                   |
            |               |                           |                   |
5 s         |<------------------- 1 --------------------|<------- 1 --------|
            |               |<----------- 1 ------------|<------- 1 --------|
10 s        |               |                           |                   |
```

```text title="with max_at_once=1"
time      call 1          call 2                      @cache             database
            |               |                           |                   |
0 s         |----------- get_report("done") ----------->|----- SELECT ----->|
            |               |-- get_report("pending") ->|                   |
            |             waits                         |                   |
            |               |                           |                   |
5 s         |<------------------- 1 --------------------|<------- 1 --------|
            |               |                           |----- SELECT ----->|
10 s        |               |<----------- 1 ------------|<------- 1 --------|
```

## Parameters

### `max_at_once`

A call over the limit waits for a free place. If there's a stale result for it, the call returns
that result right away instead, and your hooks get an `LoadLimitError`. A batch counts as one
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

```text title="Timeline"
time      your code                     @cache                   API
              |                           |                       |
0 s           |---- get_quote("AAPL") --->|--------- GET -------->|
            waits                         |                       |
              |                           |                       |
2 s       ====================== timeout=2 ends =======================
              |                           |                       |
              |<---- LoadTimeoutError ----|------ cancelled ----->|
```

`timeout` counts the wait for a place and the load together. A call past it has its load
cancelled and raises [`LoadTimeoutError`][pashe.errors.LoadTimeoutError], with the `key` and the
`timeout_seconds` as its fields. `Stale(if_error=...)` answers it as any other error of the load.

!!! warning "Only `AsyncCache` takes a timeout"

    A `def` load can't be stopped from outside its thread, so `Cache` refuses a `timeout` when you
    decorate the function.

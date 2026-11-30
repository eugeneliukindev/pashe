# timeout

`Stale(if_slow=...)` answers a slow call, but the load still runs to its end. A source that hangs
holds a task, and a place of `max_at_once`, for as long as it hangs. Give the call a hard limit
with [`timeout`][pashe.options.Load(timeout)].

!!! abstract "API Reference"

    [`timeout`][pashe.options.Load(timeout)]

```python hl_lines="16"
--8<-- "stampedes/timeout_async.py"
```

`timeout` counts the wait for a place and the load together. A call past it has its load
cancelled and raises [`LoadTimeoutError`][pashe.errors.LoadTimeoutError], with the `key` and the
`timeout_seconds` as its fields. `Stale(if_error=...)` answers it as any other error of the load.

!!! warning "Only `AsyncCache` takes a timeout"

    A `def` load can't be stopped from outside its thread, so `Cache` refuses a `timeout` when you
    decorate the function.

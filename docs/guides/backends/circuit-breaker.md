# CircuitBreaker

Until Redis is back, every call waits for its connection's timeout before it loads. Two settings
cut that wait short: short client timeouts, and a
[`CircuitBreaker`][pashe.backends.CircuitBreaker] from `pashe.backends`. The breaker skips Redis
for a while once it has failed several times in a row.

!!! abstract "API Reference"

    [`CircuitBreaker`][pashe.backends.CircuitBreaker] -
    [`NoOpBreaker`][pashe.backends.NoOpBreaker] -
    [`Breaker`][pashe.backends.Breaker]

=== "Sync"

    ```python hl_lines="38 44"
    --8<-- "backends/breaker_sync.py"


    --8<-- "backends/breaker_sync.use"
    ```

=== "Async"

    ```python hl_lines="40 46"
    --8<-- "backends/breaker_async.py"


    --8<-- "backends/breaker_async.use"
    ```

```text title="Who is asked"
call 1   closed   you --x  Redis   ---> memory ---> database    Ada
call 2   closed   you --x  Redis   ---> memory ---> database    Bob
call 3   open     you              ---> memory                  Ada
```

## `failure_threshold` and `open_for`

After [`failure_threshold`][pashe.backends.CircuitBreaker(failure_threshold)] failures in a row, Redis is
skipped for [`open_for`][pashe.backends.CircuitBreaker(open_for)]. With 5 and 10 seconds, the defaults:

| Calls | What happens |
| --- | --- |
| the first 5 while Redis is down | each waits for the client's timeout, then gets its result from the fallback or the source |
| the next ones, for 10 s | each skips Redis at once: [`CircuitOpenError`][pashe.errors.CircuitOpenError], a `BackendError`, goes to `on_error` |
| after 10 s | one call tries Redis: if Redis answers, the breaker closes; if it fails, the breaker opens for 10 s more |

## Near cache

Does a near cache use the same Redis? Give its bus the same breaker,
`RedisPubSubBus(client, breaker=breaker)`, so both skip Redis together. A hook hears when the
breaker opens and closes through `on_circuit`, so you can alert when Redis is down.

## Custom breaker

A backend takes any [`Breaker`][pashe.backends.Breaker] from `pashe.backends`. For another policy,
subclass it and write four methods:

1. [`before_call`][pashe.backends.Breaker.before_call] runs before each call to the backend, and raises
   `CircuitOpenError` to skip it.
2. [`on_success`][pashe.backends.Breaker.on_success] hears that a call was answered.
3. [`on_failure`][pashe.backends.Breaker.on_failure] hears that a call failed.
4. [`on_cancel`][pashe.backends.Breaker.on_cancel] hears that a call was cancelled, so nobody knows how it went.

[`NoOpBreaker`][pashe.backends.NoOpBreaker], which skips nothing, is the default.

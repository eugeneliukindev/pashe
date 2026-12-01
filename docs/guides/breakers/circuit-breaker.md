# CircuitBreaker

[`CircuitBreaker`][pashe.breakers.CircuitBreaker] skips a server for a while once it has failed several times in a row.

## Basic usage

Until Redis is back, every call waits for its connection's timeout before it loads. Two settings
cut that wait short: short client timeouts, and a
breaker.

=== "Sync"

    ```python hl_lines="39 45"
    --8<-- "breakers/circuit_breaker_sync.py"

    --8<-- "breakers/circuit_breaker_sync.use"
    ```

=== "Async"

    ```python hl_lines="41 47"
    --8<-- "breakers/circuit_breaker_async.py"

    --8<-- "breakers/circuit_breaker_async.use"
    ```

```text title="Timeline"
who        request 1     request 2     request 3
breaker    closed        closed        open
Redis      down          down
memory     empty         empty         Ada
SQL        SELECT        SELECT
result     MISS Ada      MISS Bob      FALLBACK Ada
-----------+-------------+-------------+-------------> time
```

## Parameters

- [`failure_threshold`][pashe.breakers.CircuitBreaker(failure_threshold)]: the failures in a row that open it. See
  [States](#states).
- [`open_for`][pashe.breakers.CircuitBreaker(open_for)]: how long it skips the server. See [States](#states).
- [`hooks`][pashe.breakers.CircuitBreaker(hooks)]: hear when it opens and closes.
- [`clock`][pashe.breakers.CircuitBreaker(clock)]: the time, for tests.

## States

With 5 failures and 10 seconds, the defaults:

| Calls | What happens |
| --- | --- |
| the first 5 while Redis is down | each waits for the client's timeout, then gets its result from the fallback or the source |
| the next ones, for 10 s | each skips Redis at once: [`CircuitOpenError`][pashe.errors.CircuitOpenError], a `BackendError`, goes to `on_error` |
| after 10 s | one call tries Redis: if Redis answers, the breaker closes; if it fails, the breaker opens for 10 s more |

A low `failure_threshold` opens at a passing glitch, a high one makes more calls wait.

## Near cache

Does a near cache use the same Redis? Give its bus the same breaker,
`RedisPubSubBus(client, breaker=breaker)`, so both skip Redis together. A hook hears when the
breaker opens and closes through `on_circuit`, so you can alert when Redis is down.

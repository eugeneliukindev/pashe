# CircuitBreaker

```python
from pashe.breakers import CircuitBreaker, NoOpBreaker
```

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
        your code                 @cache            Redis              database
            |                       |                 |                   |
            |----- get_user(1) ---->|------ GET ----->|                   |
            |                       |<---- fails -----|                   |
            |                       |-------------- SELECT -------------->|
            |<-------- Ada ---------|<--------------- Ada ----------------|
            |                       |                 |                   |
            |----- get_user(2) ---->|------ GET ----->|                   |
            |                       |<---- fails -----|                   |
            |                       |-------------- SELECT -------------->|
            |<-------- Bob ---------|<--------------- Bob ----------------|
            |                       |                 |                   |
        ==================== failure_threshold=2: it opens ====================
            |                       |                 |                   |
            |----- get_user(1) ---->|                 |                   |
            |<-------- Ada ---------|                 |                   |
            |                       |                 |                   |
        ========================== open_for=10 ends ===========================
            |                       |                 |                   |
            |----- get_user(1) ---->|------ GET ----->|                   |
```

## Parameters

| Name | What it is |
| --- | --- |
| [`failure_threshold`](#failure_threshold) | the failures in a row that open it |
| [`open_for`](#open_for) | how long it skips the server |
| [`hooks`](../../hooks/index.md) | hear when it opens and closes |
| `clock` | the time, for tests: see [Testing](../../testing.md#clock) |

## `failure_threshold`

After [`failure_threshold`][pashe.breakers.CircuitBreaker(failure_threshold)] failures in a row it opens, 5 by default.
A low one opens at a passing glitch, a high one makes more calls wait.

## `open_for`

It skips the server for [`open_for`][pashe.breakers.CircuitBreaker(open_for)], 10 seconds by default.
Then one call tries the server.

## States

With 5 failures and 10 seconds, the defaults:

| Calls | What happens |
| --- | --- |
| the first 5 while Redis is down | each waits for the client's timeout, then gets its result from the fallback or the source |
| the next ones, for 10 s | each skips Redis at once: [`CircuitOpenError`][pashe.errors.CircuitOpenError], a `BackendError`, goes to `on_error` |
| after 10 s | one call tries Redis: if Redis answers, the breaker closes; if it fails, the breaker opens for 10 s more |

## Who takes a breaker

[`RedisBackend`](../redis-backend.md#breaker), [`MemcachedBackend`](../memcached-backend.md) and
[`RedisPubSubBus`](../near-cache-backend/redis-pubsub-bus.md#breaker) take it as `breaker`. Give one breaker to everything
over the same server, so all skip it together, such as a backend and the bus of its near cache. A hook hears through
`on_circuit` when the breaker opens and closes, so you can alert when Redis is down.

## Which breaker to take

| Breaker | Take it when |
| --- | --- |
| [`CircuitBreaker`](index.md) | a server that's down makes every call wait for its timeout |
| `NoOpBreaker`, the default | that wait is fine: it skips nothing |
| [your own](breaker.md) | calls should stop on another sign than failures in a row |

# CircuitBreaker

```python
from pashe.breakers import CircuitBreaker
```

A Redis that is down makes every call wait for its connection's timeout before it loads.
[`CircuitBreaker`][pashe.breakers.CircuitBreaker] skips the server for a while once it has failed several times in a
row.

!!! note ""

    Needs a backend or a bus that takes a `breaker`: see [Who takes a breaker](index.md#who-takes-a-breaker).

## Basic usage

Give it to the backend as its `breaker`, with short timeouts of the client:

=== "Sync"

    ```python hl_lines="10 39 41 45"
    --8<-- "breakers/circuit_breaker_sync.py"

    --8<-- "breakers/circuit_breaker_sync.use"
    ```

=== "Async"

    ```python hl_lines="11 41 43 47"
    --8<-- "breakers/circuit_breaker_async.py"

    --8<-- "breakers/circuit_breaker_async.use"
    ```

## How it works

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
        ==================== max_failures=2: it opens ====================
            |                       |                 |                   |
            |----- get_user(1) ---->|                 |                   |
            |<-------- Ada ---------|                 |                   |
            |                       |                 |                   |
        ========================== open_for=10 ends ===========================
            |                       |                 |                   |
            |----- get_user(1) ---->|------ GET ----->|                   |
```

```mermaid
stateDiagram-v2
    direction LR
    [*] --> Closed
    Closed --> Open: max_failures failures in a row
    Open --> HalfOpen: open_for passed
    HalfOpen --> Closed: the one call that tries succeeds
    HalfOpen --> Open: it fails
```

With 5 failures and 10 seconds, the defaults:

| Calls | What happens |
| --- | --- |
| the first 5 while Redis is down | each waits for the client's timeout, then gets its result from the fallback or the source |
| the next ones, for 10 s | each skips Redis at once: [`CircuitOpenError`][pashe.errors.CircuitOpenError], a `BackendError`, goes to `on_error` |
| after 10 s | one call tries Redis: if Redis answers, the breaker closes; if it fails, the breaker opens for 10 s more |

## Parameters

### `max_failures`

After [`max_failures`][pashe.breakers.CircuitBreaker(max_failures)] failures in a row it opens, 5 by default.
A low one opens at a passing glitch, a high one makes more calls wait.

### `open_for`

It skips the server for [`open_for`][pashe.breakers.CircuitBreaker(open_for)], 10 seconds by default.
Then one call tries the server.

### `hooks`

They hear when it opens and closes, through `on_circuit`: see [Hooks](../hooks/index.md).

### `clock`

It tells the time. A test gives a clock of its own: see [Testing](../testing.md#clock).

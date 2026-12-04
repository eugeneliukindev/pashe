# Circuit breaker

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

    ```python hl_lines="8-12 39 41-42 45"
    --8<-- "breakers/circuit_breaker_sync.py"

    --8<-- "breakers/circuit_breaker_sync.use"
    ```

=== "Async"

    ```python hl_lines="9-13 41 43-44 47"
    --8<-- "breakers/circuit_breaker_async.py"

    --8<-- "breakers/circuit_breaker_async.use"
    ```

## How it works

```mermaid
---
config:
  sequence:
    mirrorActors: false
---
sequenceDiagram
    participant code as your code
    participant cache@{ "type": "collections" }
    participant redis@{ "type": "database", "alias": "Redis" }
    participant db@{ "type": "database", "alias": "database" }
    code->>cache: get_user(1)
    cache->>redis: GET
    redis-->>cache: fails
    cache->>db: SELECT
    db-->>cache: Ada
    cache-->>code: Ada
    code->>cache: get_user(2)
    cache->>redis: GET
    redis-->>cache: fails
    cache->>db: SELECT
    db-->>cache: Bob
    cache-->>code: Bob
    rect rgba(128, 128, 128, 0.1)
        Note over code,db: max_failures=2, it opens
        code->>cache: get_user(1)
        cache-->>code: Ada
    end
    Note over code,db: open_for=10 ends
    code->>cache: get_user(1)
    cache->>redis: GET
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

1. The first 5 calls while Redis is down each wait for the client's timeout. Then the fallback or the source answers.
2. For the next 10 s, each call skips Redis at once. A [`CircuitOpenError`][pashe.errors.CircuitOpenError], a
   `BackendError`, goes to `on_error`.
3. After 10 s, one call tries Redis. If Redis answers, the breaker closes. If it fails, the breaker opens for 10 s more.

!!! warning "Keep the client's timeouts short"

    The breaker opens only after `max_failures` calls have each waited for the timeout. A long timeout makes them wait
    long.

## Tune when it opens

After [`max_failures`][pashe.breakers.CircuitBreaker(max_failures)] failures in a row it opens, 5 by default.
A low one opens at a passing glitch, a high one makes more calls wait.

It skips the server for [`open_for`][pashe.breakers.CircuitBreaker(open_for)], 10 seconds by default.
Then one call tries the server.

## Alert when it opens

Its [`hooks`][pashe.breakers.CircuitBreaker(hooks)] hear when it opens and closes, through
[`on_circuit`](../hooks/index.md#hear-of-a-breaker).

## Set the time in tests

A test gives it a [`clock`][pashe.breakers.CircuitBreaker(clock)] of its own, and
[moves the time forward](../testing.md#move-the-time-forward).

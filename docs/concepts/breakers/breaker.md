# Custom breaker

```python
from pashe.breakers import Breaker
```

[`Breaker`][pashe.breakers.Breaker] is the base class of a breaker of your own.

## Basic usage

Subclass it for another policy. This one skips Redis while your own flag says so, as during its upgrade:

=== "Sync"

    ```python hl_lines="6-9 32 51"
    --8<-- "breakers/custom_sync.py"

    --8<-- "breakers/custom_sync.use"
    ```

=== "Async"

    ```python hl_lines="8-11 35 54"
    --8<-- "breakers/custom_async.py"

    --8<-- "breakers/custom_async.use"
    ```

## Implement the methods

A breaker writes four methods:

1. [`before_call`][pashe.breakers.Breaker.before_call] runs before each call to the server, and raises
   `CircuitOpenError` to skip it.
2. [`on_success`][pashe.breakers.Breaker.on_success] hears that a call was answered.
3. [`on_failure`][pashe.breakers.Breaker.on_failure] hears that a call failed.
4. [`on_cancel`][pashe.breakers.Breaker.on_cancel] hears that a call was cancelled, so nobody knows how it went.

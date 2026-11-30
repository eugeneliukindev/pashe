# Custom breaker

For another policy, subclass [`Breaker`][pashe.breakers.Breaker] and write four methods.

!!! abstract "API Reference"

    [`Breaker`][pashe.breakers.Breaker]

1. [`before_call`][pashe.breakers.Breaker.before_call] runs before each call to the server, and raises
   `CircuitOpenError` to skip it.
2. [`on_success`][pashe.breakers.Breaker.on_success] hears that a call was answered.
3. [`on_failure`][pashe.breakers.Breaker.on_failure] hears that a call failed.
4. [`on_cancel`][pashe.breakers.Breaker.on_cancel] hears that a call was cancelled, so nobody knows how it went.

This one skips Redis while your own flag says so, as during its upgrade:

=== "Sync"

    ```python hl_lines="51"
    --8<-- "breakers/custom_sync.py"


    --8<-- "breakers/custom_sync.use"
    ```

=== "Async"

    ```python hl_lines="54"
    --8<-- "breakers/custom_async.py"


    --8<-- "breakers/custom_async.use"
    ```

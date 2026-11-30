# set

You know the new result, so nobody has to ask for it: [`get_name.set(result, ...)`][pashe.CachedFunction.set] stores it
under the call those arguments make, fresh for the `ttl` of the function.

!!! abstract "API Reference"

    [`CachedFunction.set`][pashe.CachedFunction.set]

=== "Sync"

    ```python
    --8<-- "methods/set_sync.py"


    --8<-- "methods/set_sync.use"
    ```

=== "Async"

    ```python
    --8<-- "methods/set_async.py"


    --8<-- "methods/set_async.use"
    ```

A load in another process may store the old result over yours: see [Races](index.md#races).

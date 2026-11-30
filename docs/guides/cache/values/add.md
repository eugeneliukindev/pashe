# add

[`add`][pashe.Values.add] stores a value that calls read later, such as the first of several results: of two
processes that add one key, one stores. To run a job in one process at a time, take a
[lock](../../locks/index.md): it's extended while the job runs and freed when it ends.

!!! abstract "API Reference"

    [`Values.add`][pashe.Values.add]

=== "Sync"

    ```python
    --8<-- "values/add_sync.py"


    --8<-- "values/add_sync.use"
    ```

=== "Async"

    ```python
    --8<-- "values/add_async.py"


    --8<-- "values/add_async.use"
    ```

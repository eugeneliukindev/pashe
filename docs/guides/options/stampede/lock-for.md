# lock_for

`share_loads` still leaves one load per process. With ten processes, that's ten loads. Take a
lock in the backend with [`lock_for`][pashe.options.Stampede(lock_for)], and you're down to one
load for all of them.

!!! abstract "API Reference"

    [`lock_for`][pashe.options.Stampede(lock_for)]

=== "Sync"

    ```python hl_lines="34"
    --8<-- "stampedes/lock_for_sync.py"


    --8<-- "stampedes/lock_for_sync.use"
    ```

=== "Async"

    ```python hl_lines="38"
    --8<-- "stampedes/lock_for_async.py"


    --8<-- "stampedes/lock_for_async.use"
    ```

```text title="Who is asked"
process 1   MISS   you ---> cache ---> database    40, under the lock
process 2   HIT    you ---> cache                  40, waited for process 1
```

## Lock time

`lock_for` is the longest time the lock is held. If a process dies while it holds the lock, the
lock frees itself after that time. Set it higher than your slowest load.

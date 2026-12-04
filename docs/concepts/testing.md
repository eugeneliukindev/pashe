# Testing

This page shows how to test code that caches. Each test gets its own cache, time moves forward
without sleeping, and the same tests run against Redis.

## Give each test a cache in memory

Your code under test takes its cache from outside. So each test can hand it a cache of its own,
in memory. You don't need Redis, and no entries leak from one test into the next.

=== "Sync"

    ```python hl_lines="1-2 17"
    --8<-- "testing/loaded_once_sync.py"
    ```

=== "Async"

    ```python hl_lines="1-2 17"
    --8<-- "testing/loaded_once_async.py"
    ```

### Silence the warning of one process

Some options only pay off over a backend that other processes see, such as
[`lock_ttl`][pashe.options.Stampede(lock_ttl)], or a near cache in front of shared memory. Over a
memory backend they still work, but pashe warns with
[`OneProcessWarning`][pashe.errors.OneProcessWarning], as in production they'd mean a mistake.
In tests that swap Redis for memory on purpose, turn that one warning off, and keep every other:

```toml
[tool.pytest.ini_options]
filterwarnings = ["error", "ignore::pashe.errors.OneProcessWarning"]
```

## Move the time forward

A cache asks its [`clock`][pashe.Cache(clock)] for the wall time, and a memory backend asks its own clock when entries
expire. In a test, you move both clocks forward instead of sleeping:

=== "Sync"

    ```python hl_lines="3-6 8 11 19 28 38"
    --8<-- "testing/stale_clock_sync.py"
    ```

=== "Async"

    ```python hl_lines="3-6 8 11 19 28 38 40"
    --8<-- "testing/stale_clock_async.py"
    ```

!!! warning "Give the cache and the backend the same clock"

    Move one alone, and they disagree on what has expired.

## Check how a call was answered

A hook's [`on_call`][pashe.hooks.Hook.on_call] hears how each call was answered. So your test can check how the cache
behaves, not only what it returns, as the example above does.

## Test against a real Redis

Some behaviour depends on Redis itself, such as a near cache over two processes, or a bus.
[testcontainers](https://testcontainers.com) starts one for
the test session:

=== "Sync"

    ```python hl_lines="7-8 19"
    --8<-- "testing/redis_container_sync.py"
    ```

=== "Async"

    ```python hl_lines="7-8 19"
    --8<-- "testing/redis_container_async.py"
    ```

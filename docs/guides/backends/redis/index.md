# RedisBackend

[`RedisBackend`][pashe.contrib.redis.RedisBackend], from the `redis` extra, keeps entries in Redis
or Valkey, on one node or in a cluster. Every process that uses the same server shares the entries.

!!! abstract "API Reference"

    [`RedisBackend`][pashe.contrib.redis.RedisBackend]

=== "Sync"

    ```python
    --8<-- "backends/redis_sync.py"
    ```

=== "Async"

    ```python
    --8<-- "backends/redis_async.py"
    ```

[`AsyncRedisBackend`][pashe.contrib.redis.AsyncRedisBackend] takes a `redis.asyncio.Redis`. The
backend takes over its client and closes it when it's done.

Which servers it works with: [Supported servers](../index.md#supported-servers).

## Failures

When Redis is down, a cached call loads from the source, and the error goes to `on_error`.
[Fallback](../../cache/fallback.md) shows how to spare the source meanwhile.

## `breaker`

[`breaker`][pashe.contrib.redis.RedisBackend(breaker)] skips Redis for a while after it failed
several times in a row, so calls don't wait for its timeout:

=== "Sync"

    ```python hl_lines="38 44"
    --8<-- "backends/breaker_sync.py"


    --8<-- "backends/breaker_sync.use"
    ```

=== "Async"

    ```python hl_lines="40 46"
    --8<-- "backends/breaker_async.py"


    --8<-- "backends/breaker_async.use"
    ```

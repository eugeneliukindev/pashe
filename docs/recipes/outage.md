# Survive a Redis outage

Redis goes down, and your service must neither stop nor flood the database.

## A fallback and a breaker

The example's Redis is down on purpose. Three calls cost one query:

=== "Sync"

    ```python hl_lines="8-13 40 42-47 50"
    --8<-- "recipes/outage_sync.py"

    --8<-- "recipes/outage_sync.use"
    ```

=== "Async"

    ```python hl_lines="9-14 42 44-49 52"
    --8<-- "recipes/outage_async.py"

    --8<-- "recipes/outage_async.use"
    ```

## What happens

1. A call tries Redis and fails in 0.1 s: the timeouts are short, and redis-py doesn't try again.
2. It loads from the source, and the fallback keeps the result in memory for 30 s.
3. After five failures the breaker skips Redis for 10 s, so calls don't wait at all.
4. Each error goes to the hooks. Without one, nobody would notice.

!!! warning "Turn the retries of redis-py off"

    redis-py 8 tries a failed command again for more than 4 seconds. With its default, each of those first five calls
    would wait that long.

See [Fallback](../concepts/cache/fallback.md).

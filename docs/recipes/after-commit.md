# Invalidate after a commit

One function writes, and another commits: a dependency that opens the session for every route.

## Wait for the commit

Invalidated before the commit, a read in between would store the old row again. `after_commit` waits for it:

=== "Sync"

    ```python
    --8<-- "integrations/sqlalchemy_sync.py"
    ```

=== "Async"

    ```python
    --8<-- "integrations/sqlalchemy_async.py"
    ```

## Other frameworks

- With Django, use `transaction.on_commit`: see [Django](../guides/frameworks/wsgi/django.md#invalidation).
- When the function that writes commits too, put
  [`@cache.invalidates`](../guides/cache/invalidation/invalidates.md) on it.

See [SQLAlchemy](../guides/frameworks/sqlalchemy.md).

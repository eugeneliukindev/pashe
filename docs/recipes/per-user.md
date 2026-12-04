# Cache per-user data

Orders of a customer are cached, and nobody should read an email in your Redis.

## A hashed key

The key holds a hash of the email under your secret. The tag does too, so the write builds it with `format`:

=== "Sync"

    ```python hl_lines="6-7 28-30 33 40"
    --8<-- "recipes/per_user_sync.py"

    --8<-- "recipes/per_user_sync.use"
    ```

=== "Async"

    ```python hl_lines="7-8 30-33 36 43"
    --8<-- "recipes/per_user_async.py"

    --8<-- "recipes/per_user_async.use"
    ```

!!! warning "A key names everything the result depends on"

    With `key="orders"`, the second customer would get the first one's orders.

!!! warning "Keep the secret out of Redis"

    Keep it where your other secrets live, not beside the data. Give every process the same one: with another, its
    keys differ and it shares no result.

See [key](../concepts/cache/key.md) and [Security](../deep-dive/security.md).

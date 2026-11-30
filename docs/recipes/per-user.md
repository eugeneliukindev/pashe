# Cache data of one user

Orders of a customer are cached, and nobody should read an email in your Redis.

## A hashed key

The key holds a hash of the email under your secret. The tag does too, so the write builds it with `fill`:

=== "Sync"

    ```python hl_lines="33 40"
    --8<-- "recipes/per_user_sync.py"


    --8<-- "recipes/per_user_sync.use"
    ```

=== "Async"

    ```python hl_lines="36 43"
    --8<-- "recipes/per_user_async.py"


    --8<-- "recipes/per_user_async.use"
    ```

## What to watch

- Put everything the result depends on into the key. With `key="orders"`, the second customer would get the
  first one's
  orders.
- Keep the secret out of Redis, and the same in every process.

See [key](../guides/cache/key/index.md) and [Security](../deep-dive/security.md).

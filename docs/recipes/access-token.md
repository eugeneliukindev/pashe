# Keep an access token

A provider hands out tokens, and tells how long each one is valid.

## TTL from the token

The token is kept as long as it's valid, minus a minute, so no call uses one that is about to end:

=== "Sync"

    ```python hl_lines="5-6 21 24"
    --8<-- "shop/token_sync.py"

    --8<-- "shop/token_sync.use"
    ```

=== "Async"

    ```python hl_lines="5-6 21-23 26"
    --8<-- "shop/token_async.py"

    --8<-- "shop/token_async.use"
    ```

See [ttl](../concepts/cache/options/index.md#set-how-long-a-result-lives).

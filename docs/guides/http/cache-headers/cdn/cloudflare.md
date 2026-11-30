# CloudflareZone

[`CloudflareZone`][pashe.contrib.cdn.cloudflare.CloudflareZone] purges a zone. The `token` needs the permission
Cache Purge, and `key_secret` is the one of the cache when the tags have `{name:hmac}`.

!!! abstract "API Reference"

    [`CloudflareZone`][pashe.contrib.cdn.cloudflare.CloudflareZone]

[`AsyncCloudflareZone`][pashe.contrib.cdn.cloudflare.AsyncCloudflareZone] takes an `async def` of `send`.

=== "Sync"

    ```python hl_lines="30 38 39 49"
    --8<-- "web/cdn_purge_sync.py"
    ```

=== "Async"

    ```python hl_lines="32 40 41 51"
    --8<-- "web/cdn_purge_async.py"
    ```

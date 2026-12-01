# CloudflareZone

- API: [`CloudflareZone`][pashe.contrib.cdn.cloudflare.CloudflareZone]
  { .pashe-api }

`CloudflareZone` purges a zone. The `token` needs the permission
Cache Purge, and `key_secret` is the one of the cache when the tags have `{name:hmac}`.

[`AsyncCloudflareZone`][pashe.contrib.cdn.cloudflare.AsyncCloudflareZone] takes an `async def` of `send`.

=== "Sync"

    ```python hl_lines="30 38 39 49"
    --8<-- "web/cdn_purge_sync.py"
    ```

=== "Async"

    ```python hl_lines="32 40 41 51"
    --8<-- "web/cdn_purge_async.py"
    ```

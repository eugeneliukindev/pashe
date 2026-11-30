# FastlyService

[`FastlyService`][pashe.contrib.cdn.fastly.FastlyService] purges a service of Fastly. The methods are those of
[`CloudflareZone`](cloudflare.md), and a `service_id` takes the place of the `zone_id`.

!!! abstract "API Reference"

    [`FastlyService`][pashe.contrib.cdn.fastly.FastlyService]

=== "Sync"

    ```python hl_lines="30 38 49"
    --8<-- "web/cdn_purge_fastly_sync.py"
    ```

=== "Async"

    ```python hl_lines="32 40 51"
    --8<-- "web/cdn_purge_fastly_async.py"
    ```

`send` is your function, as in [CloudflareZone](cloudflare.md).

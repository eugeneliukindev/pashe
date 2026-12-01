# FastlyService

```python
from pashe.contrib.cdn.fastly import FastlyService
```

[`FastlyService`][pashe.contrib.cdn.fastly.FastlyService] purges the tags of a service of Fastly.

Needs: a [CDN](index.md) that keeps the responses, with `TagHeader.SURROGATE_KEY`. No extra.

## Basic usage

=== "Sync"

    ```python hl_lines="30 38 49"
    --8<-- "web/cdn_purge_fastly_sync.py"
    ```

=== "Async"

    ```python hl_lines="32 40 51"
    --8<-- "web/cdn_purge_fastly_async.py"
    ```

## Parameters

It takes what [`CloudflareZone`](cloudflare.md#parameters) takes, with `service_id` in place of `zone_id`, and has the
same [methods](cloudflare.md#methods).

### `service_id`

[`service_id`][pashe.contrib.cdn.fastly.FastlyService(service_id)] is the service.

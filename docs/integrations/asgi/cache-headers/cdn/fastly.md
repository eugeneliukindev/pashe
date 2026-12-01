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

## Differences from CloudflareZone

It has the methods of [`CloudflareZone`](cloudflare.md), and takes the same, but one:

| Name | What it is |
| --- | --- |
| [`service_id`][pashe.contrib.cdn.fastly.FastlyService(service_id)] | which service, in place of `zone_id` |

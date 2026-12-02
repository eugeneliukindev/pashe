# Fastly

[`Fastly`][pashe.cdn.Fastly] is the API of a service of Fastly, for a [`Purger`](purger.md).

| | |
| --- | --- |
| Import | `from pashe.cdn import Fastly` |
| Needs | a [CDN](index.md) that keeps the responses, with `TagHeader.SURROGATE_KEY`. No extra |

## Basic usage

=== "Sync"

    ```python hl_lines="32 40 51"
    --8<-- "web/cdn_purge_fastly_sync.py"
    ```

=== "Async"

    ```python hl_lines="34 42 53"
    --8<-- "web/cdn_purge_fastly_async.py"
    ```

## Parameters

### `service_id`

[`service_id`][pashe.cdn.Fastly(service_id)] is the service.

### `token`

[`token`][pashe.cdn.Fastly(token)] is an API token that may purge by key.

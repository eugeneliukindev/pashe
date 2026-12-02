# Cloudflare

[`Cloudflare`][pashe.cdn.Cloudflare] is the API of a zone of Cloudflare, for a [`Purger`](purger.md).

| | |
| --- | --- |
| Import | `from pashe.cdn import Cloudflare` |
| Needs | a [CDN](index.md) that keeps the responses, with `TagHeader.CACHE_TAG`. No extra |

## Basic usage

```python
purger = Purger(send, Cloudflare(zone_id="your zone", token="your token"))
```

The whole example is on the page of [`Purger`](purger.md#basic-usage).

## Parameters

### `zone_id`

[`zone_id`][pashe.cdn.Cloudflare(zone_id)] is the zone.

### `token`

[`token`][pashe.cdn.Cloudflare(token)] is an API token with the permission Cache Purge.

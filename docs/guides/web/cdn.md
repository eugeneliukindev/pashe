# Behind a CDN

A CDN keeps a response close to your users, so most requests never reach your service. But it
keeps the response for its TTL, even after the data changed. Let's make the CDN keep it, and
purge it by the same tags the cache invalidates.

```python hl_lines="4 11 14"
--8<-- "web/cdn_fastapi.py:show"
```

A response then looks like this:

```console
cache-control: no-cache
cdn-cache-control: max-age=59, stale-while-revalidate=30
cache-tag: product:1,products
cache-status: pashe; hit; ttl=59
```

The CDN keeps it for its TTL, and answers stale while it fetches a new one, as
`Stale(while_revalidate=30)` says. The client gets `no-cache` and asks the CDN each time, so a
purge reaches it at once.

## Who keeps a response

| [`sharing`][pashe.asgi.CacheHeadersMiddleware(sharing)] | Who keeps a response, and by which header |
| --- | --- |
| `Sharing.PRIVATE`, the default | the client alone: `Cache-Control: private` |
| `Sharing.PUBLIC` | the client and every shared cache: `Cache-Control: public` |
| `Sharing.CDN` | a CDN, by `CDN-Cache-Control` of RFC 9213: Cloudflare, Akamai |
| `Sharing.SURROGATE` | a CDN, by `Surrogate-Control`: Fastly, Varnish |

## Tags for a purge

| [`tag_header`][pashe.asgi.CacheHeadersMiddleware(tag_header)] | Header | Tags apart by |
| --- | --- | --- |
| `TagHeader.SURROGATE_KEY` | `Surrogate-Key`, of Fastly | spaces |
| `TagHeader.CACHE_TAG` | `Cache-Tag`, of Cloudflare | commas |
| `TagHeader.EDGE_CACHE_TAG` | `Edge-Cache-Tag`, of Akamai | commas |
| `TagHeader.XKEY` | `xkey`, of the Varnish module | spaces |

The tags are those of the cached calls, as `invalidate_tags` takes them. After you invalidate a
tag, call your CDN's purge API with the same tag: pashe sends no purge itself.

!!! warning "A tag the header can't name"

    A tag with a space or a comma, or tags past 16 KB, can't go in the header. Then the response
    is kept by no shared cache: a CDN could never purge it.

## Recap

- `sharing=Sharing.CDN` or `Sharing.SURROGATE`: the CDN keeps the response, the client asks again.
- `tag_header=` names the tags, and a purge by tag drops the responses of a tag.

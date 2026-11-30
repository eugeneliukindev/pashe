# WSGI

The middleware of [`pashe.wsgi`][pashe.wsgi] works in every WSGI framework, and needs no extra. Your functions use
`Cache`.

!!! abstract "API Reference"

    [`CacheHeadersMiddleware`][pashe.wsgi.CacheHeadersMiddleware]

## What to take

| You want | Take |
| --- | --- |
| headers for browsers and CDNs | [`CacheHeadersMiddleware`](../../http/cache-headers/index.md) |
| a limit of a view | [`@limiter.limited`](../../ratelimit/count.md): there's no WSGI middleware |
| the cache of Django | [`PasheCache`](django/index.md#pashecache) |

## Any framework

[Flask](flask.md) and [Django](django/index.md) have pages of their own. In another framework, wrap the application:

```python
--8<-- "web/wsgi_sync.py"
```

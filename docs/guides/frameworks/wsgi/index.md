# WSGI

The middleware of [`pashe.wsgi`][pashe.wsgi] works in every WSGI framework, and needs no extra. Your functions use
`Cache`.

## What to take

| You want | Take |
| --- | --- |
| headers for browsers and CDNs | [`CacheHeadersMiddleware`](../../http/cache-headers.md) |
| a limit of a view | [`@limiter.limited`](../../ratelimit/index.md#a-call): there's no WSGI middleware |
| the cache of Django | [`PasheCache`](django.md#pashecache) |

## Any framework

[Flask](flask.md) and [Django](django.md) have pages of their own. In another framework, wrap the application:

```python
--8<-- "web/wsgi_sync.py"
```

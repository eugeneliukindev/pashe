# ASGI and WSGI

pashe has middlewares for both. Your framework may have a page of its own.

## ASGI

The middlewares of [`pashe.asgi`][pashe.asgi] work in every ASGI framework, and need no extra. Your functions use
`AsyncCache`.

### What to take

| You want | Take |
| --- | --- |
| headers for browsers and CDNs | [`CacheHeadersMiddleware`](cache-headers.md) |
| a limit for the application or for a route | [`RateLimitMiddleware`](rate-limit.md) |
| a limit as a FastAPI dependency | [`rate_limit`](fastapi.md#rate_limit) |
| an endpoint's result in the cache | [`@cache` on the endpoint](endpoints.md) |

### Any framework

[Starlette](starlette.md), [Litestar](litestar.md) and [FastAPI](fastapi.md) have pages of their own. In another
framework, wrap the application: `app = CacheHeadersMiddleware(app, hook=headers)`.

## WSGI

The middleware of [`pashe.wsgi`][pashe.wsgi] works in every WSGI framework, and needs no extra. Your functions use
`Cache`.

### What to take

| You want | Take |
| --- | --- |
| headers for browsers and CDNs | [`CacheHeadersMiddleware`](cache-headers.md) |
| a limit of a view | [`@limiter.limited`](../concepts/rate-limits.md#a-call): there's no WSGI middleware |
| the cache of Django | [`PasheCache`](django.md#pashecache) |

### Any framework

[Flask](flask.md) and [Django](django.md) have pages of their own. In another framework, wrap the application:

```python
--8<-- "web/wsgi_sync.py"
```

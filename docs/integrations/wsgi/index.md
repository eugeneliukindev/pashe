# pashe.wsgi

The middleware of [`pashe.wsgi`][pashe.wsgi] is for a sync app: your functions use `Cache`.

| | |
| --- | --- |
| Import | `from pashe.wsgi import CacheHeadersMiddleware, RateLimitMiddleware`<br>`from pashe.web import CacheHeadersHook` |
| Needs | no extra. Any WSGI framework takes it: the page of [Flask](flask.md) shows where to put it |

## Choosing

| You want | Use |
| --- | --- |
| headers for browsers and CDNs | [`CacheHeadersMiddleware`](../asgi/cache-headers/index.md) |
| a limit of every request | [`RateLimitMiddleware`][pashe.wsgi.RateLimitMiddleware], as the [ASGI one](../asgi/rate-limit.md) |
| a limit of a view | [`@limiter.limited`](../../concepts/rate-limiter/index.md#limited) |
| the cache of Django | [`PasheCache`](django.md#pashecache) |

## Basic usage

A middleware wraps the application, so it works in a framework that has no page here:

```python
--8<-- "web/wsgi_sync.py"
```

## Differences from pashe.asgi

It has the same middleware, with the same parameters, for `Cache`, `RateLimiter` and threads:

| Name | What it is |
| --- | --- |
| [`CacheHeadersMiddleware`][pashe.wsgi.CacheHeadersMiddleware] | a response without `Content-Length` passes as it is |
| [`RateLimitMiddleware`][pashe.wsgi.RateLimitMiddleware] | `key` takes the WSGI environment, such as `environ["REMOTE_ADDR"]` |

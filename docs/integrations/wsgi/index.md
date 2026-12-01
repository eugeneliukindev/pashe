# pashe.wsgi

```python
from pashe.wsgi import CacheHeadersHook, CacheHeadersMiddleware
```

The middleware of [`pashe.wsgi`][pashe.wsgi] is for a sync app: your functions use `Cache`.

Needs: no extra. Any WSGI framework takes it: the page of [Flask](flask.md) shows where to put it.

## What to take

| You want | Take |
| --- | --- |
| headers for browsers and CDNs | [`CacheHeadersMiddleware`](../asgi/cache-headers/index.md) |
| a limit of a view | [`@limiter.limited`](../../concepts/rate-limiter/index.md#limited): there's no WSGI middleware |
| the cache of Django | [`PasheCache`](django.md#pashecache) |

## Basic usage

A middleware wraps the application, so it works in a framework that has no page here:

```python
--8<-- "web/wsgi_sync.py"
```

## Differences from pashe.asgi

It has the same [`CacheHeadersMiddleware`](../asgi/cache-headers/index.md), with the same parameters, for `Cache` and threads:

| Name | What it is |
| --- | --- |
| [`CacheHeadersMiddleware`][pashe.wsgi.CacheHeadersMiddleware] | a response without `Content-Length` passes as it is |
| RateLimitMiddleware | none: limit a view with [`@limiter.limited`](../../concepts/rate-limiter/index.md#limited) |

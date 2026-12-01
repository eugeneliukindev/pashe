# pashe.asgi

```python
from pashe.asgi import CacheHeadersHook, CacheHeadersMiddleware, RateLimitMiddleware
```

The middlewares of [`pashe.asgi`][pashe.asgi] are for an async app: your functions use `AsyncCache`.

Needs: no extra. Any ASGI framework takes these: the pages of [Starlette](starlette.md), [Litestar](litestar.md) and
[FastAPI](fastapi.md) show where to put them.

## What to take

| You want | Take |
| --- | --- |
| headers for browsers and CDNs | [`CacheHeadersMiddleware`](cache-headers/index.md) |
| a limit for the application or for a route | [`RateLimitMiddleware`](rate-limit.md) |
| a limit as a FastAPI dependency | [`rate_limit`](fastapi.md#rate_limit) |
| an endpoint's result in the cache | [`@cache` on the endpoint](endpoints.md) |

## Basic usage

A middleware wraps the application, so it works in a framework that has no page here:

```python
--8<-- "web/asgi_any.py"
```

A framework has a place of its own for middlewares, and one alone may go on a route.

# ASGI

The middlewares of [`pashe.asgi`][pashe.asgi] work in every ASGI framework, and need no extra. Your functions use
`AsyncCache`.

!!! abstract "API Reference"

    [`CacheHeadersMiddleware`][pashe.asgi.CacheHeadersMiddleware] -
    [`RateLimitMiddleware`][pashe.asgi.RateLimitMiddleware]

## What to take

| You want | Take |
| --- | --- |
| headers for browsers and CDNs | [`CacheHeadersMiddleware`](../../http/cache-headers/index.md) |
| a limit for the application or for a route | [`RateLimitMiddleware`](../../http/rate-limit.md) |
| a limit as a FastAPI dependency | [`rate_limit`](fastapi.md#rate_limit) |
| an endpoint's result in the cache | [`@cache` on the endpoint](../../http/endpoint.md) |

## Any framework

[Starlette](starlette.md), [Litestar](litestar.md) and [FastAPI](fastapi.md) have pages of their own. In another
framework, wrap the application: `app = CacheHeadersMiddleware(app, hook=headers)`.

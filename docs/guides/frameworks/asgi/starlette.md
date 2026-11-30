# Starlette

Starlette takes the middlewares of [`pashe.asgi`][pashe.asgi] for the application, and for a route.

!!! abstract "API Reference"

    [`CacheHeadersMiddleware`][pashe.asgi.CacheHeadersMiddleware] -
    [`RateLimitMiddleware`][pashe.asgi.RateLimitMiddleware]

## Headers

[`CacheHeadersMiddleware`](../../http/cache-headers/index.md) goes on the application:

```python
--8<-- "web/headers_starlette.py"
```

## Application limit

[`RateLimitMiddleware`](../../http/rate-limit.md) limits every request:

```python hl_lines="21-23 32"
--8<-- "web/rate_limit_starlette.py"
```

## Route limit

Give the middleware to a `Route`, and the limit is of that route alone:

```python
--8<-- "web/rate_limit_route_starlette.py"
```

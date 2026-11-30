# Litestar

Litestar takes the middlewares of [`pashe.asgi`][pashe.asgi] in a `DefineMiddleware`, for the application, and for a
route.

!!! abstract "API Reference"

    [`CacheHeadersMiddleware`][pashe.asgi.CacheHeadersMiddleware] -
    [`RateLimitMiddleware`][pashe.asgi.RateLimitMiddleware]

## Headers

[`CacheHeadersMiddleware`](../../http/cache-headers/index.md) goes on the application:

```python
--8<-- "web/headers_litestar.py"
```

## Route limit

[`RateLimitMiddleware`](../../http/rate-limit.md) limits a route:

```python hl_lines="16 24 32"
--8<-- "web/rate_limit_litestar.py"
```

!!! note "mypy and Litestar"

    Litestar types ASGI with TypedDicts, while Starlette, httpx and pashe type it with mappings.
    So mypy refuses any Starlette-style ASGI middleware in `DefineMiddleware`, which is what the
    `type: ignore` above is for. The code runs fine as it is.

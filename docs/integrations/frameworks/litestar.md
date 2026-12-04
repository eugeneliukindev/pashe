# Litestar

!!! note ""

    Needs Litestar.

It takes a middleware in `DefineMiddleware(...)`, for the application or for a route.

## Application

[`CacheHeadersMiddleware`](../http-caching/cache-headers.md) goes on the application:

```python hl_lines="8-10 28 41-44"
--8<-- "web/headers_litestar.py"
```

## Route

[`RateLimitMiddleware`](../rate-limit.md) limits a route:

```python hl_lines="9-12 14-16 24 32"
--8<-- "web/rate_limit_litestar.py"
```

??? info "Why the `type: ignore`"

    Litestar types ASGI with TypedDicts, while Starlette, httpx and pashe type it with mappings.
    So mypy refuses any Starlette-style ASGI middleware in `DefineMiddleware`, which is what the
    `type: ignore` above is for. The code runs fine as it is.

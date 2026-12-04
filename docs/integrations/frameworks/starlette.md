# Starlette

!!! note ""

    Needs Starlette.

It takes a middleware in `Middleware(...)`, for the application or for a route.

## Application

Give the application its [`CacheHeadersMiddleware`](../http-caching/cache-headers.md), its
[`RateLimitMiddleware`](../rate-limit.md), or both:

```python hl_lines="11-13 36 48-51"
--8<-- "web/headers_starlette.py"
```

## Route

Give the middleware to a `Route`, and the limit is of that route alone:

```python hl_lines="12-15 17-19 35-40"
--8<-- "web/rate_limit_route_starlette.py"
```

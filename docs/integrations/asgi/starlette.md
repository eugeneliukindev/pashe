# Starlette

| | |
| --- | --- |
| Needs | Starlette |

It takes a middleware in `Middleware(...)`, for the application or for a route.

## Application

Give the application its [`CacheHeadersMiddleware`](cache-headers/index.md), its
[`RateLimitMiddleware`](rate-limit.md), or both:

```python
--8<-- "web/headers_starlette.py"
```

## Route

Give the middleware to a `Route`, and the limit is of that route alone:

```python
--8<-- "web/rate_limit_route_starlette.py"
```
